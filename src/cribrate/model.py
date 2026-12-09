"""Projects, claims and the state derived from their records.

A claim lists checks.  Machines run them.  A check passes, fails, is found
to be one that could not have failed (`vacuous`), or leaves questions for a
person (`ask`).  There is no score.  What is reported for a claim is, for
each thing it needs, how that was established, and whether a named person
has signed the resulting brief.

Nothing here is stored as state.  Results, answers, signatures and audits
are immutable records (see `store`); each names the digest of the content
it is about, and the state of a claim is computed from the claim file, the
files it points to and the set of records.  Edit the content and whatever
was about the old content no longer applies.
"""

from __future__ import annotations

import contextlib
import datetime
import hashlib
import json
import os
import platform
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from . import __version__, canonical, proc, signing
from . import store as _store
from .store import SCHEMA, Store, payload

CONFIG = "cribrate.yml"
IMPORTANCE = {"high": 3, "medium": 2, "low": 1}

# What must be established for each kind of claim.
REQUIRED = {
    "theorem-formal": ["derivation", "statement", "assumptions"],
    "theorem-prose": ["derivation"],
    "empirical": ["execution", "protocol", "analysis"],
    "computational": ["execution", "fidelity"],
    "literature": ["sources"],
}
# What each check type can establish, and the class of evidence it gives.
# Fixed here on purpose: a claim file cannot say that a check covers more.
TYPES = {
    "lean": (["derivation", "assumptions"], "proof kernel"),
    "command": (["execution"], "executed"),
    "rerun": (["execution"], "re-executed"),
    "values": (["execution"], "recomputed"),
    "rule": (["analysis"], "recomputed"),
    "git-order": (["protocol"], "version history"),
    "differential": (["fidelity"], "independent recomputation"),
    "citation": (["sources"], "registry lookup"),
    "quote": (["sources"], "text match"),
    "reading": (["statement", "derivation", "fidelity", "sources", "analysis"], "read by a person"),
}
# Options by which the author's side narrows or loosens a check.  Each use
# is printed on the brief, so that it is the signer's choice and not a silent one.
LOOSENERS = {"lines", "max", "allow_axioms", "build", "tolerance", "title_threshold", "allow_constructs",
             "cross", "expect", "question", "statement_files", "self_test", "from"}
# Every option a check may carry.  Anything else is an error, so a typo
# cannot silently switch a safeguard off.
COMMON = {"id", "type", "timeout", "cwd"}
OPTIONS = {
    "lean": {"shell", "dir", "module", "theorems", "witnesses", "statement_files", "build", "allow_axioms", "allow_constructs",
             "launcher", "env"},
    "command": {"shell", "run", "expect", "mutate", "max", "cross", "files", "launcher", "env"},
    "rerun": {"shell", "run", "produces", "tolerance", "files", "launcher", "env"},
    "values": {"values", "files", "launcher", "env"},
    "rule": {"data", "rules", "otherwise", "claimed", "files", "self_test"},
    "git-order": {"before", "after", "frozen_until", "pinned", "from"},
    "differential": {"shell", "reference", "candidate", "inputs", "tolerance", "independent", "files", "launcher", "env"},
    "citation": {"sources", "title_threshold"},
    "quote": {"quotes"},
    "reading": {"establishes", "files", "question", "minutes"},
}
# Checks that execute project code depend on the whole tree unless `files` narrows them.
TREE_TYPES = {"command", "rerun", "differential"}
# Checks whose commands go through `launcher:` and get `env:`.
RUNS_CODE = TREE_TYPES | {"lean", "values"}
# What under cribrate's own directory is its state or configuration, not project files.
OWN_STATE = {"claims", "records", "results", "decisions", "signers"}
# How a rule's self-test may perturb the data (see checks.deterministic.rule).
PERTURB = {"scale", "offset", "shuffle"}
# Bumped when a check's logic changes in a way that should void earlier results.
CACHE_EPOCH = 3
# Subjects digest files with the rule of spec/canonical.md section 3 (text files with LF line endings,
# NFC paths), so a Windows checkout with core.autocrlf gives the same subjects as Linux.  Results
# written before, whose subjects digest raw bytes, still count while the raw bytes are what they
# were (see Project.state); new results always get the new subject.
SUBJECT_FILES = "files:spec-3"
# Worst first: the status a check takes when several results disagree.
SEVERITY = ["fail", "vacuous", "ask", "pass"]
PROSE = {"fail": "fails", "vacuous": "could not have failed", "ask": "has questions waiting",
         "pending": "has not run", "out of date": "is out of date", "missing": "lacks a file", "pass": "passes",
         "error": "could not be run"}
# The kind of a question, for `next --kind` and `inbox --kind`: the type of the check that
# asks it, except that a `command` check asks about surviving mutants.
QUESTION_KINDS = {"command": "mutant"}
YES, NO, UNSURE = "yes", "no", "unsure"


class CribrateError(Exception):
    pass


def _lock_file(fh) -> None:
    """Take an exclusive, non-blocking lock on an open file; OSError if held."""
    if os.name == "nt":
        import msvcrt
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)


def sha(data: bytes | str) -> str:
    return hashlib.sha256(data.encode() if isinstance(data, str) else data).hexdigest()


def norm(text: str) -> str:
    return " ".join(str(text).split())


def now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def question(basis: str, text: str, context: str = "", minutes: float = 2,
             answers: tuple[str, str] = ("yes", "no"), look: list | None = None) -> dict:
    """A question for a person.  `basis` identifies the point at issue
    independently of line numbers.  `answers` are the words for the answer
    that lets the check pass and the answer that fails it.  `look` lists
    [path, line] places to open.  The key is assigned by the core
    (`Project.key_questions`), never by a check."""
    return dict(basis=norm(basis), question=text, context=context, minutes=minutes,
                answers=list(answers), look=look or [])


def write_atomic(path: Path, text: str) -> None:
    """Write UTF-8 text with LF line endings atomically (see `store.write_atomic`)."""
    _store.write_atomic(path, text)


def read_text(path: Path) -> str:
    """A project file cribrate itself reads (claim files, configuration):
    UTF-8 whatever the locale, a leading BOM ignored."""
    return Path(path).read_text(encoding="utf-8-sig")


@dataclass
class Claim:
    id: str
    title: str
    kind: str
    statement: str
    importance: str = "medium"
    public: bool = False
    artifacts: list[str] = field(default_factory=list)
    checks: list[dict] = field(default_factory=list)
    requires: list[str] = field(default_factory=list)
    waived: dict[str, str] = field(default_factory=dict)
    path: Path | None = None

    def check(self, check_id: str) -> dict:
        for c in self.checks:
            if c["id"] == check_id:
                return c
        raise CribrateError(f"`{self.id}` has no check `{check_id}`")


def find_root(start: Path | None = None) -> Path:
    here = (start or Path.cwd()).resolve()
    for d in [here, *here.parents]:
        if (d / CONFIG).exists():
            return d
    raise CribrateError(f"no {CONFIG} found here or above; run `cribrate init` in the project's top folder")


def covers(check: dict) -> list[str]:
    can = TYPES[check["type"]][0]
    if check["type"] == "lean":
        return ["derivation"] + (["assumptions"] if check.get("witnesses") else [])
    if check["type"] == "reading":
        want = check.get("establishes")
        if want not in can:
            raise CribrateError(f"reading check `{check['id']}`: `establishes` must be one of {', '.join(can)}")
        return [want]
    return list(can)


def check_env_option(value, where: str) -> None:
    """`env:` is a mapping from variable names to a value, or to null to unset the variable."""
    if value is None:
        return
    if not isinstance(value, dict) or not all(isinstance(k, str) and k and "=" not in k for k in value):
        raise CribrateError(f"{where}`env` must map variable names to values, or to null to unset one: "
                            "`env: {PYTHONPATH: null, OMP_NUM_THREADS: \"2\"}`")
    if any(isinstance(v, (dict, list)) for v in value.values()):
        raise CribrateError(f"{where}`env`: each value is a string, or null to unset the variable")


def check_launcher_option(value, where: str) -> None:
    """`launcher:` is an argv prefix; null or [] means none."""
    if value is not None and not (isinstance(value, list) and all(isinstance(a, (str, int)) for a in value)):
        raise CribrateError(f"{where}`launcher` is a list of arguments put before each command, such as "
                            "[uv, run]; null or [] runs commands directly")


def check_options(c: dict) -> None:
    """Options whose shape can be checked without running anything."""
    where = f"check `{c['id']}`: "
    if "env" in c:
        check_env_option(c["env"], where)
    if "launcher" in c:
        check_launcher_option(c["launcher"], where)
    if "self_test" in c:
        st = c["self_test"]
        usage = ("`self_test` is {perturb: [{key: DATA.PATH, by: scale | offset | shuffle}]} "
                 "and/or {reason: why the rule cannot be self-tested}")
        if not isinstance(st, dict) or not st or set(st) - {"perturb", "reason"}:
            raise CribrateError(where + usage)
        if "reason" in st and not str(st["reason"] or "").strip():
            raise CribrateError(where + "`self_test: {reason: ...}` needs a reason; it is printed on the brief")
        if "perturb" in st and not isinstance(st["perturb"], list):
            raise CribrateError(where + usage)
        for p in st.get("perturb") or []:
            if not isinstance(p, dict) or not p.get("key") or set(p) - {"key", "by"} \
                    or p.get("by", "scale") not in PERTURB:
                raise CribrateError(where + usage)
    if c["type"] == "git-order" and "from" in c and not str(c["from"] or "").strip():
        raise CribrateError(where + "`from` is the heading the registered text starts at")


def line_of(path: Path, needle: str) -> int:
    for i, line in enumerate(read_text(path).split("\n"), 1):
        if needle in line:
            return i
    return 1


def load_claim(path: Path) -> Claim:
    """Parse and validate one claim file.  Every error names the file, the
    line where that can be told, and what to change."""
    def bad(msg, needle=None):
        where = f"{path.name}:{line_of(path, needle)}" if needle else path.name
        return CribrateError(f"{where}: {msg}")

    try:
        d = yaml.safe_load(read_text(path)) or {}
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None)
        raise CribrateError(f"{path.name}:{mark.line + 1 if mark else 1}: not valid YAML: "
                            f"{getattr(e, 'problem', e)}") from None
    if not isinstance(d, dict):
        raise bad("a claim file is a mapping with id, title, kind, statement and checks")
    if d.get("schema", SCHEMA) != SCHEMA:
        raise bad(f"written for schema {d['schema']}; this cribrate reads schema {SCHEMA}. Upgrade cribrate.", "schema")
    for key in ("id", "title", "kind", "statement"):
        if not d.get(key):
            raise bad(f"missing `{key}`; add a line `{key}: ...`")
    if str(d["id"]) != path.stem:
        raise bad(f"the id `{d['id']}` must equal the file name `{path.stem}`", "id:")
    if d["kind"] not in REQUIRED:
        raise bad(f"unknown kind `{d['kind']}`; use one of {', '.join(REQUIRED)}", "kind:")
    if d.get("importance", "medium") not in IMPORTANCE:
        raise bad("importance must be high, medium or low", "importance:")
    unknown = set(d) - {"schema", "id", "title", "kind", "statement", "importance", "public", "artifacts", "checks", "waive"}
    if unknown:
        raise bad(f"unknown key(s) {', '.join(sorted(unknown))}", sorted(unknown)[0])
    checks, seen = list(d.get("checks") or []), set()
    for c in checks:
        if not isinstance(c, dict) or not c.get("id") or c.get("type") not in TYPES:
            raise bad(f"every check needs an `id` and a `type` among {', '.join(TYPES)}",
                      f"id: {c.get('id')}" if isinstance(c, dict) and c.get("id") else "checks:")
        needle = f"id: {c['id']}"
        if c["id"] in seen:
            raise bad(f"two checks are called `{c['id']}`; rename one", needle)
        seen.add(c["id"])
        unknown = set(c) - COMMON - OPTIONS[c["type"]]
        if unknown:
            raise bad(f"check `{c['id']}` ({c['type']}) has unknown option(s) {', '.join(sorted(unknown))}; "
                      f"allowed: {', '.join(sorted(OPTIONS[c['type']]))}", needle)
        try:
            covers(c)
            check_options(c)
        except CribrateError as e:
            raise bad(str(e), needle) from None
    waived = {k: str(v or "") for k, v in (d.get("waive") or {}).items()}
    if any(not v.strip() for v in waived.values()):
        raise bad("skipping a need requires a reason: `waive: {need: \"why\"}`", "waive")
    if set(waived) - set(REQUIRED[d["kind"]]):
        raise bad(f"`waive` names something a {d['kind']} claim does not need; it needs "
                  f"{', '.join(REQUIRED[d['kind']])}", "waive")
    return Claim(id=str(d["id"]), title=str(d["title"]), kind=d["kind"], statement=str(d["statement"]),
                 importance=d.get("importance", "medium"), public=bool(d.get("public", False)),
                 artifacts=list(d.get("artifacts") or []), checks=checks,
                 requires=[o for o in REQUIRED[d["kind"]] if o not in waived], waived=waived, path=path)


class Project:
    def __init__(self, root: Path | None = None, signers: Path | None = None, strict: bool = True):
        self.root = find_root(root)
        try:
            self.config = yaml.safe_load(read_text(self.root / CONFIG)) or {}
        except yaml.YAMLError as e:
            raise CribrateError(f"{CONFIG}: not valid YAML: {e}") from None
        if self.config.get("schema", SCHEMA) != SCHEMA:
            raise CribrateError(f"{CONFIG}: written for schema {self.config['schema']}; this cribrate reads "
                                f"schema {SCHEMA}. Upgrade cribrate.")
        try:
            check_env_option(self.config.get("env"), f"{CONFIG}: ")
            check_launcher_option(self.config.get("launcher"), f"{CONFIG}: ")
        except CribrateError as e:
            raise CribrateError(str(e)) from None
        ignore = self.config.get("ignore")
        if ignore is not None and not (isinstance(ignore, list) and all(isinstance(i, str) for i in ignore)):
            raise CribrateError(f"{CONFIG}: `ignore` is a list of paths that are never inputs, such as "
                                "[verification/**, docs/**]")
        base = self.root / self.config.get("dir", "cribrate")
        self.base = base
        self.claims_dir = base / "claims"
        self.store = Store(base / "records")
        self.signers_file = Path(signers) if signers else base / "signers"
        self.own_signers = signers is not None
        # None: solo mode (typed names).  A dict: only these keys count.
        self.signers = (signing.load_signers(read_text(self.signers_file))
                        if self.signers_file.exists() else None)
        if signers and self.signers is None:
            raise CribrateError(f"signers file {signers} not found")
        self.work = self.root / ".cribrate"
        self.legacy = [d.name for d in (base / "results", base / "decisions") if d.is_dir() and any(d.iterdir())]
        self.claims, self.errors = {}, []
        for path in sorted(self.claims_dir.glob("*.yml")):
            try:
                self.claims[path.stem] = load_claim(path)
            except CribrateError as e:
                if strict:
                    raise
                self.errors.append(str(e))
        self._hashes: dict[tuple[Path, bool], str] = {}
        self._state: dict[str, dict] = {}
        self._who: dict[str, dict] = {}

    def refresh(self) -> None:
        """Forget everything read from disk (after a run or an edit)."""
        self._hashes.clear()
        self._state.clear()
        self.store._cache.clear()

    def claim(self, cid: str) -> Claim:
        if cid not in self.claims:
            raise CribrateError(f"no claim `{cid}`; there " + (f"are: {', '.join(self.claims)}" if self.claims
                                else "are none yet (create one with `cribrate new`)"))
        return self.claims[cid]

    @contextlib.contextmanager
    def lock(self):
        """One run at a time per project.  The operating system releases the
        lock when the process ends, however it ends."""
        self.work.mkdir(exist_ok=True)
        with open(self.work / "lock", "a+b") as fh:
            try:
                _lock_file(fh)
            except OSError:
                raise CribrateError("another `cribrate run` is working in this project; wait for it to finish") from None
            yield

    # ------------------------------ digests ------------------------------

    def files(self, patterns: list[str]) -> list[Path]:
        """Files matching the patterns, confined to the project.  A pattern
        ending in `?` may match nothing.

        Patterns are stored paths with wildcards (spec/canonical.md 4.3),
        matched against the names as they are on disk, case-sensitively on
        every platform, so a claim file selects the same files on Linux,
        macOS and Windows.  As with Python's glob in cribrate 0.1, a
        wildcard does not match a name that begins with a dot unless the
        pattern segment does.  A pattern whose matches differ only in case
        (or NFC/NFD form) is refused: they would be one file elsewhere."""
        out: list[Path] = []
        listings: dict = {}                                 # directory listings, read once per call
        for pat in patterns:
            optional = pat.endswith("?")
            pat = pat.rstrip("?")
            try:
                stored = canonical.normalize_path(pat)
            except canonical.CanonicalError as e:
                raise CribrateError(f"path `{pat}` leaves the project or is not a project path "
                                    f"(write it relative to the project, with /): {e}") from None
            hits = sorted({h for h in self._expand([], stored.split("/"), listings, set())
                           if ".lake" not in h.split("/") and not h.rsplit("/", 1)[-1].startswith("CribrateProbe")},
                          key=lambda h: [ord(c) for c in h])
            clash = canonical.case_collisions(hits)
            if clash:
                raise CribrateError(f"`{pat}` matches {' and '.join(clash[0])}, which are one file on Windows and "
                                    "macOS; rename one of them")
            if not hits and not optional:
                raise FileNotFoundError(pat)
            out.extend(self.root / h for h in hits)
        return out

    def _listing(self, rel: list[str], listings: dict) -> dict[str, bool] | None:
        """The names in the project directory `rel` as stored on disk, each
        with whether it is a directory; None if it is not a directory."""
        key = "/".join(rel)
        if key not in listings:
            try:
                with os.scandir(self.root.joinpath(*rel)) as it:
                    found = {}
                    for e in it:
                        try:
                            found[e.name] = e.is_dir()
                        except OSError:
                            continue
                    listings[key] = found
            except OSError:
                listings[key] = None
        return listings[key]

    def _expand(self, rel: list[str], pats: list[str], listings: dict, active: set):
        """Project-relative paths of the files under `rel` that `pats` match."""
        if not pats:
            return
        here = self._listing(rel, listings)
        if not here:
            return
        pat, rest = pats[0], pats[1:]
        if pat == "**":
            yield from self._expand(rel, rest, listings, active)       # zero segments
            # `active`: the directories `**` is inside, so that a link leading back up ends the descent.
            active = active | {os.path.realpath(self.root.joinpath(*rel))}
            for name, is_dir in here.items():
                if name.startswith("."):
                    continue
                if is_dir:
                    if os.path.realpath(self.root.joinpath(*rel, name)) in active:
                        continue
                    yield from self._expand(rel + [name], pats, listings, active)
                elif not rest and self.root.joinpath(*rel, name).is_file():
                    yield "/".join(rel + [name])
            return
        wild = "*" in pat or "?" in pat
        if wild:
            names = [n for n in here if (pat.startswith(".") or not n.startswith(".")) and canonical.glob_match(pat, n)]
        else:                                               # a literal segment: a lookup, not a scan
            key = ("nfc", "/".join(rel))
            if key not in listings:
                index: dict[str, list[str]] = {}
                for n in here:
                    index.setdefault(unicodedata.normalize("NFC", n), []).append(n)
                listings[key] = index
            names = listings[key].get(unicodedata.normalize("NFC", pat), [])
        for name in names:
            is_dir = here[name]
            if rest:
                if is_dir:
                    yield from self._expand(rel + [name], rest, listings, active)
            elif not is_dir and (self.root.joinpath(*rel, name)).is_file():
                yield "/".join(rel + [name])

    def tree(self) -> list[str]:
        """Every file git knows about (tracked, or untracked and not
        ignored), without cribrate's own state and configuration (the
        claim files, records, signers file and cribrate.yml); all files if
        not a git repository.  Other files under cribrate's directory, such
        as helper scripts in cribrate/tools/, are project files and are in."""
        base = self.base.relative_to(self.root).as_posix() + "/"
        r = proc.git(["ls-files", "-co", "--exclude-standard", "-z"], self.root)
        if r.returncode == 0:
            names = [n for n in r.stdout.split("\0") if n]
        else:
            skip = {".git", ".cribrate", ".lake", ".venv", "node_modules", "__pycache__", ".pytest_cache"}
            names = [p.relative_to(self.root).as_posix() for p in self.root.rglob("*")
                     if p.is_file() and not skip & set(p.relative_to(self.root).parts)]

        def own_state(n: str) -> bool:
            return n.startswith(base) and n[len(base):].split("/", 1)[0] in OWN_STATE
        return sorted(n for n in names if not own_state(n) and not n.startswith(".cribrate/") and n != CONFIG
                      and (self.root / n).is_file())

    def ignored(self) -> set[str]:
        """The files that `ignore:` in cribrate.yml says are never inputs (notes, documentation)."""
        patterns = self.config.get("ignore") or []
        if not patterns:
            return set()
        return {f.relative_to(self.root).as_posix() for f in self.files([p.rstrip("?") + "?" for p in patterns])}

    def inputs_tree(self) -> list[str]:
        """The files a check that runs project code depends on by default: `tree` without `ignore:`."""
        names = self.tree()
        skip = self.ignored()
        return [n for n in names if n not in skip] if skip else names

    def settings(self, check: dict | None = None) -> tuple[list | None, dict]:
        """The launcher and the environment changes for a check's commands:
        the project's `launcher:` and `env:`, overridden by the check's own.
        A check's `launcher:` replaces the project's (null or [] for none);
        its `env:` is applied over the project's, a null value unsetting a
        variable."""
        launcher = self.config.get("launcher")
        env = dict(self.config.get("env") or {})
        if check is not None:
            if "launcher" in check:
                launcher = check["launcher"]
            env.update(check.get("env") or {})
        return (list(launcher) if launcher else None), env

    def child_environment(self, check: dict | None = None) -> dict[str, str]:
        """The environment a check's commands actually get: cribrate's scrubbed
        environment, with `env:` applied, as changed by an `env` launcher
        (`env -u PYTHONPATH ...`)."""
        launcher, changes = self.settings(check)
        return proc.through_launcher(proc.child_env(changes=changes), launcher)

    def path_problems(self) -> list[str]:
        """Why the project's files would not check out alike everywhere
        (spec/canonical.md 4.2): paths that are one file on a
        case-insensitive file system, and names Windows cannot create.
        `lint` reports them as errors."""
        names = self.tree()
        out = [f"{' and '.join(g)} differ only in case or Unicode form, so they are one file on Windows and "
               "macOS; rename one of them" for g in canonical.case_collisions(names)]
        for n in names:
            out += [f"{n}: {why}" for why in canonical.windows_problems(n)]
        return out

    def check_inputs(self, claim: Claim, check: dict) -> list[str]:
        from .checks import HANDLERS
        handler = HANDLERS[check["type"]]
        extra = handler.inputs(check) if getattr(handler, "inputs", None) else []
        if self.depends_on_tree(check):
            extra = extra + self.inputs_tree()
        return sorted(set(list(claim.artifacts) + extra))

    def depends_on_tree(self, check: dict) -> bool:
        """Whether a check's result depends on every file git sees (less `ignore:`)."""
        runs_code = check["type"] in TREE_TYPES or (
            check["type"] == "values" and any("run" in v for v in check.get("values") or []))
        return runs_code and not check.get("files")

    def _hash(self, f: Path, legacy: bool = False) -> str:
        """The digest of a file in a subject: `rule:hex` by the spec's rule,
        or (legacy) the sha256 of its raw bytes, as results written by
        cribrate 0.1 and the first 0.2 builds used."""
        key = (f, legacy)
        if key not in self._hashes:
            data = f.read_bytes()
            self._hashes[key] = (sha(data) if legacy else
                                 str(canonical.artifact_digest(canonical.relative_path(f, self.root), data)))
        return self._hashes[key]

    def _key(self, f: Path, legacy: bool = False) -> str:
        rel = f.relative_to(self.root).as_posix()
        return rel if legacy else canonical.normalize_path(rel)

    def manifest(self, claim: Claim, check: dict, legacy: bool = False) -> dict[str, str]:
        """The files a check's result depends on, with their digests."""
        return {self._key(f, legacy): self._hash(f, legacy) for f in self.files(self.check_inputs(claim, check))}

    def subject(self, claim: Claim, check: dict, legacy: bool = False) -> str:
        """The digest a result is about: the claim's kind and statement, the
        check as written, and every file it depends on.  Raises
        FileNotFoundError if one is missing.  `legacy` gives the subject
        as it was computed before SUBJECT_FILES, from raw bytes."""
        from .checks import HANDLERS
        handler = HANDLERS[check["type"]]
        parts = [f"epoch:{CACHE_EPOCH}", "kind:" + claim.kind,
                 "statement:" + sha(norm(claim.statement)),
                 "spec:" + sha(json.dumps(check, sort_keys=True, default=str))]
        if not legacy:
            parts.insert(1, SUBJECT_FILES)
        from .checks import BEHAVIOUR
        if BEHAVIOUR.get(check["type"], 1) > 1:            # the check's own logic changed: see checks.BEHAVIOUR
            parts.append(f"behaviour:{check['type']}:{BEHAVIOUR[check['type']]}")
        extra = handler.extra(self, check) if getattr(handler, "extra", None) else None
        if extra is not None:                               # e.g. the commits a history check relies on
            parts.append("extra:" + sha(extra))
        parts += [f"{name}:{h}" for name, h in sorted(self.manifest(claim, check, legacy).items())]
        return sha("\n".join(parts))

    def env_digest(self, check: dict, legacy: bool = False) -> str:
        """What the result was produced with, as far as the project fixes it:
        the setup lines and the toolchain files.  A change is reported; it
        does not void results or signatures."""
        from .checks import HANDLERS
        handler = HANDLERS[check["type"]]
        parts = ["setup:" + sha(str(self.config.get("setup", "")))]
        if self.config.get("launcher"):                     # only when set, so older digests stay the same
            parts.append("launcher:" + sha(json.dumps(self.config["launcher"], default=str)))
        if self.config.get("env"):                          # likewise
            parts.append("env:" + sha(json.dumps(self.config["env"], sort_keys=True, default=str)))
        if getattr(handler, "env_inputs", None):
            parts += [f"{self._key(f, legacy)}:{self._hash(f, legacy)}"
                      for f in self.files(handler.env_inputs(check))]
        return sha("\n".join(parts))

    def env_info(self, check: dict | None = None) -> dict:
        r = proc.git(["rev-parse", "HEAD"], self.root)
        info = dict(cribrate=__version__, python=platform.python_version(), platform=platform.platform(),
                    git=r.stdout.strip() if r.returncode == 0 else "")
        # PYTHONPATH can change what a check's commands import: recorded as the commands get it,
        # after the project's and the check's `env:` and an `env` launcher.
        if check is None or check["type"] in RUNS_CODE:
            value = proc.env_get(self.child_environment(check), "PYTHONPATH")
            if value is not None:
                info["pythonpath"] = value
        return info

    # ------------------------------ records ------------------------------

    def key_questions(self, claim: Claim, check: dict, items: list[dict]) -> list[dict]:
        """Bind each question to everything that gives it its meaning: the
        claim, its kind and statement, the check, what the check is meant to
        establish, the wording, and the point at issue.  Change any of them
        and an earlier answer no longer applies."""
        out = []
        for e in items:
            key = sha("\n".join([claim.id, claim.kind, sha(norm(claim.statement)), check["id"], check["type"],
                                 str(check.get("establishes", "")), norm(e["question"]), e["basis"]]))
            out.append(dict(e, key=key))
        return out

    def add_result(self, claim: Claim, check: dict, subject: str, res: dict, seconds: float) -> dict:
        res = dict(res, questions=self.key_questions(claim, check, res.get("questions") or []))
        # An ERROR record replaces nothing: a check that could not be run leaves the verdict it had.
        old = [] if res.get("status") == "error" else \
            [r["id"] for r in self.store.all(claim.id)
             if r.get("kind") == "result" and r.get("subject") == subject and not r.get("corrupt")
             and r["body"]["check"] == check["id"]]
        rec = dict(schema=SCHEMA, kind="result", claim=claim.id, subject=subject, at=now(),
                   actor=dict(name="cribrate " + __version__), supersedes=sorted(old),
                   body=dict(res, check=check["id"], seconds=round(seconds, 1), env=self.env_info(check),
                             env_digest=self.env_digest(check)))
        write_atomic(self.work / "manifests" / f"{subject}.json", json.dumps(self.manifest(claim, check)))
        self._state.pop(claim.id, None)
        return self.store.add(rec)

    def who(self, rec: dict) -> dict:
        """Whether a person's record counts, and under what name.
        With a signers file, only a valid signature by a listed key counts,
        and the name is the one the file gives that key.  Without one the
        typed name is taken as it stands and labelled as such."""
        if rec["id"] in self._who:
            return self._who[rec["id"]]
        typed = (rec.get("actor") or {}).get("name", "")
        out = dict(ok=False, name=typed, how="", fingerprint="", why="")
        if rec.get("sig"):
            try:
                fp = signing.fingerprint(signing.verify(payload(rec), rec["sig"]))
            except signing.SigningError as e:
                out["why"] = f"signature invalid: {e}"
                fp = None
            if fp and self.signers is not None:
                if fp in self.signers:
                    out.update(ok=True, name=self.signers[fp]["name"], how="signed", fingerprint=fp)
                else:
                    out.update(why=f"signed by a key that is not in the signers file ({fp})", fingerprint=fp)
            elif fp:
                out.update(ok=True, how="signed, key not enrolled", fingerprint=fp)
        elif self.signers is not None:
            out["why"] = "not signed, and this project accepts only signed records"
        else:
            out.update(ok=True, how="unsigned name")
        self._who[rec["id"]] = out
        return out

    def _person_record(self, kind: str, claim: str, subject: str, body: dict, supersedes: list[str],
                       by: str | None = None) -> dict:
        ident = signing.identity()
        name = (by or ident.get("name") or "").strip()
        if not name:
            raise CribrateError("whose name? Set it once with `cribrate identity --name \"Your Name\"`")
        rec = dict(schema=SCHEMA, kind=kind, claim=claim, subject=subject, at=now(), actor=dict(name=name),
                   supersedes=sorted(supersedes), body=body)
        if ident.get("key"):
            try:
                rec["sig"] = signing.sign(payload(rec), Path(ident["key"]))
            except signing.SigningError as e:
                raise CribrateError(str(e)) from None
        if self.signers is not None:
            if not rec.get("sig"):
                raise CribrateError("this project accepts only signed records; set your key with "
                                    "`cribrate identity --key ~/.ssh/id_ed25519`")
            fp = signing.fingerprint(signing.verify(payload(rec), rec["sig"]))
            if fp not in self.signers:
                raise CribrateError(f"your key ({fp}) is not in {self.signers_file.relative_to(self.root).as_posix()}; "
                                    "add it with `cribrate identity --enroll` and have the change reviewed")
        self._state.pop(claim, None)
        return self.store.add(rec)

    # ------------------------------- state -------------------------------

    def _why_changed(self, claim: Claim, check: dict, old: list[dict]) -> str:
        """Best effort: what differs from the content of the last result."""
        if not old:
            return "not run yet"
        last = max(old, key=lambda r: r.get("at", ""))
        path = self.work / "manifests" / f"{last['subject']}.json"
        try:
            before = json.loads(path.read_text(encoding="utf-8"))
            # A manifest written before SUBJECT_FILES holds raw sha256 digests, without a rule prefix.
            legacy = any(":" not in str(v) for v in before.values())
            after = self.manifest(claim, check, legacy=legacy)
        except (OSError, json.JSONDecodeError, AttributeError):
            return "its content changed since it ran"
        diff = sorted(n for n in set(before) | set(after) if before.get(n) != after.get(n))
        if not diff:
            return "the statement or the check itself changed since it ran"
        return ", ".join(diff[:3]) + (f" and {len(diff) - 3} more" if len(diff) > 3 else "") + " changed since it ran"

    def state(self, claim: Claim) -> dict:
        """Everything known about a claim, computed from its file, the files
        it names and its records."""
        if claim.id in self._state:
            return self._state[claim.id]
        records = self.store.all(claim.id)
        good = [r for r in records if not r.get("corrupt") and r.get("schema") == SCHEMA]
        problems = [f"record {r['id'][:12]} has been altered or is unreadable" for r in records if r.get("corrupt")]
        problems += [f"record {r['id'][:12]} is of schema {r.get('schema')}, which this version cannot read"
                     for r in records if not r.get("corrupt") and r.get("schema") != SCHEMA]
        people = []
        for r in good:
            if r["kind"] != "result":
                w = self.who(r)
                if w["ok"]:
                    people.append(r)
        # A record that does not count is reported until a record that does count replaces it.
        replaced = {i for r in people for i in r.get("supersedes") or []}
        stray = [r for r in good if r["kind"] != "result" and not self.who(r)["ok"] and r["id"] not in replaced]
        problems += [f"{r['kind']} {r['id'][:12]} in the name of {self.who(r)['name'] or '?'} does not count: "
                     f"{self.who(r)['why']}" for r in stray]
        answers = Store.heads([r for r in people if r["kind"] == "answer"])
        checks, questions = {}, []
        for c in claim.checks:
            ran = [r for r in good if r["kind"] == "result" and r["body"].get("check") == c["id"]]
            # ERROR records (the check could not be run) keep its machine time; they are never a verdict.
            mine = [r for r in ran if r["body"].get("status") != "error"]
            try:
                subject = self.subject(claim, c)
            except FileNotFoundError as e:
                checks[c["id"]] = dict(status="missing", summary=f"file not found: {e}", subject="", results=[],
                                       questions=[], env_changed=False)
                continue
            results = Store.heads([r for r in mine if r["subject"] == subject])
            errors = [r for r in ran if r not in mine and r["subject"] == subject]
            if not results and errors:
                last = max(errors, key=lambda r: r.get("at", ""))
                checks[c["id"]] = dict(status="error", summary=last["body"].get("summary", ""), subject=subject,
                                       results=[], questions=[], env_changed=False, errors=errors)
                continue
            if not results and mine:
                # A result written before SUBJECT_FILES still counts while the raw bytes it was about are
                # unchanged.  The check then keeps that subject, so signatures made over it stay valid.
                old = self.subject(claim, c, legacy=True)
                results = Store.heads([r for r in mine if r["subject"] == old])
                if results:
                    subject = old
            if not results:
                checks[c["id"]] = dict(status="out of date" if ran else "pending",
                                       summary=self._why_changed(claim, c, ran), subject=subject, results=[],
                                       questions=[], env_changed=False)
                continue
            worst = min(results, key=lambda r: SEVERITY.index(r["body"]["status"]))
            status, qs, seen = worst["body"]["status"], [], set()
            for r in results:
                for q in r["body"].get("questions") or []:
                    if q["key"] in seen:
                        continue
                    seen.add(q["key"])
                    heads = [a for a in answers if a["subject"] == q["key"]]
                    said = {a["body"]["answer"] for a in heads}
                    st = ("open" if not said else "conflict" if {YES, NO} <= said else NO if NO in said
                          else UNSURE if UNSURE in said else YES)
                    qs.append(dict(q, check=c["id"], claim=claim.id, state=st, records=heads,
                                   kind=QUESTION_KINDS.get(c["type"], c["type"]),
                                   replaces=[a["id"] for a in heads] + [r["id"] for r in stray if r["subject"] == q["key"]],
                                   importance=claim.importance))
            if status in ("pass", "ask"):
                status = ("fail" if any(q["state"] in (NO, "conflict") for q in qs)
                          else "ask" if any(q["state"] in ("open", UNSURE) for q in qs) else "pass")
            summary = worst["body"].get("summary", "")
            if any(q["state"] == "conflict" for q in qs):
                summary = "people gave opposite answers to a question; " + summary
            env_then = worst["body"].get("env_digest")
            env_changed = env_then != self.env_digest(c) and env_then != self.env_digest(c, legacy=True)
            checks[c["id"]] = dict(status=status, summary=summary, subject=subject, results=results, questions=qs,
                                   env_changed=env_changed)
            questions += qs
        for n, q in enumerate(questions, 1):
            q["n"], q["ref"] = n, f"{claim.id}#{n}"
        needs = {}
        for ob in claim.requires:
            cs = [c for c in claim.checks if ob in covers(c)]
            needs[ob] = dict(checks=[c["id"] for c in cs], how=sorted({TYPES[c["type"]][1] for c in cs}),
                             done=bool(cs) and all(checks[c["id"]]["status"] == "pass" for c in cs))
        blockers = [f"check `{i}` {PROSE[s['status']]}: {s['summary']}" for i, s in checks.items() if s["status"] != "pass"]
        blockers += [f"nothing establishes `{ob}`" for ob, e in needs.items() if not e["checks"]]
        narrowed = self.narrowed(claim)
        parts = [f"schema:{SCHEMA}", claim.id, claim.kind, ",".join(claim.requires), sha(norm(claim.statement)),
                 sha(json.dumps(narrowed))]
        for cid, s in sorted(checks.items()):
            parts.append(f"{cid}:{s['status']}:{s['subject']}")
            parts += sorted(f"{q['key']}:{q['state']}" for q in s["questions"])
        digest = sha("\n".join(parts))
        covered = sorted({r["id"] for s in checks.values() for r in s["results"]}
                         | {a["id"] for q in questions for a in q["records"]})
        present = {r["id"] for r in good}
        signed, lapsed = [], []
        for r in Store.heads([r for r in people if r["kind"] == "signature"]):
            if r["body"].get("retracted"):
                continue
            w = self.who(r)
            entry = dict(record=r, name=w["name"], how=w["how"], fingerprint=w["fingerprint"],
                         relation=r["body"].get("relation", ""), at=r["at"], minutes=r["body"].get("minutes"))
            gone = [i for i in r["body"].get("covers") or [] if i not in present]
            if r["subject"] == digest and not gone and not blockers:
                signed.append(entry)
            else:
                lapsed.append(dict(entry, why=self._why_lapsed(claim, r, checks, gone)))
        out = dict(checks=checks, questions=questions, needs=needs, blockers=blockers, narrowed=narrowed,
                   digest=digest, covers=covered, signed=signed, lapsed=lapsed, problems=problems,
                   stage="open" if blockers else "signed" if signed else "ready",
                   audits=[r for r in people if r["kind"] == "audit"])
        self._state[claim.id] = out
        return out

    def _why_lapsed(self, claim: Claim, sig: dict, checks: dict, gone: list[str]) -> str:
        if gone:
            return f"{len(gone)} of the records it covered are no longer in the repository"
        b = sig["body"]
        if b.get("statement") and b["statement"] != sha(norm(claim.statement)):
            return "the statement changed"
        then = b.get("checks") or {}
        changed = [i for i, s in checks.items() if then.get(i) != s["subject"]]
        if changed:
            s = checks[changed[0]]
            reason = s["summary"] if s["status"] in ("out of date", "missing") else "its content changed"
            return f"check `{changed[0]}`: {reason}" + (f" (and {len(changed) - 1} more)" if len(changed) > 1 else "")
        return "an answer or a result changed"

    def narrowed(self, claim: Claim) -> list[str]:
        """Everything by which the claim file narrows what is checked."""
        out = [f"`{ob}` is skipped, with the reason: {why}" for ob, why in claim.waived.items()]
        for c in claim.checks:
            for k in sorted(LOOSENERS & set(c)):
                out.append(f"check `{c['id']}` sets `{k}: {c[k]}`")
            if c.get("files") and (c["type"] in TREE_TYPES or c["type"] == "values"):
                out.append(f"check `{c['id']}` is tied only to {c['files']}, not to the whole project")
            elif self.config.get("ignore") and self.depends_on_tree(c):
                out.append(f"check `{c['id']}` is not tied to the files cribrate.yml ignores "
                           f"({', '.join(self.config['ignore'])})")
            for f in c.get("mutate") or []:
                if isinstance(f, dict) and f.get("lines"):
                    out.append(f"check `{c['id']}` varies only lines {f['lines']} of {f['path']}")
        return out

    def stage(self, claim: Claim) -> str:
        """open | ready (every check passes, awaiting a signature) | signed"""
        return self.state(claim)["stage"]

    # ------------------------------ people -------------------------------

    def inbox(self) -> list[dict]:
        """Questions waiting for a person, most important claims first;
        those set aside as `unsure` come last."""
        items = [q for c in self.claims.values() for q in self.state(c)["questions"]
                 if q["state"] in ("open", UNSURE, "conflict")]
        items.sort(key=lambda q: (q["state"] == UNSURE, -IMPORTANCE[q["importance"]], q["claim"], q["n"]))
        return items

    def find_question(self, ref: str) -> dict:
        """By `claim#n`, or by the start of its key."""
        if "#" in ref:
            cid, _, n = ref.partition("#")
            qs = self.state(self.claim(cid))["questions"]
            if not n.isdigit() or not 1 <= int(n) <= len(qs):
                raise CribrateError(f"`{cid}` has " + (f"questions 1 to {len(qs)}" if qs else "no questions")
                                    + "; see `cribrate inbox`")
            return qs[int(n) - 1]
        hits = [q for c in self.claims.values() for q in self.state(c)["questions"] if q["key"].startswith(ref)]
        if len(hits) != 1:
            raise CribrateError(f"`{ref}` names {len(hits)} questions; use the form CLAIM#N shown by `cribrate inbox`")
        return hits[0]

    def answer(self, ref: str, word: str, reason: str = "", by: str | None = None,
               seconds: int | None = None) -> dict:
        q = self.find_question(ref)
        yes, no = (w.lower().replace(" ", "-") for w in q["answers"])
        word = word.lower().replace(" ", "-")
        value = {yes: YES, "yes": YES, no: NO, "no": NO, UNSURE: UNSURE}.get(word)
        if value is None:
            raise CribrateError(f"answer {q['ref']} with one of: {yes}, {no}, unsure")
        if value == YES and not reason.strip():
            raise CribrateError(f"`{yes}` needs a reason (-m \"...\"): it is what a reader will be shown")
        body = dict(check=q["check"], answer=value, word=q["answers"][0] if value == YES else
                    q["answers"][1] if value == NO else UNSURE, question=q["question"])
        if reason.strip():
            body["reason"] = reason.strip()
        if seconds is not None:
            body["seconds"] = int(seconds)
        rec = self._person_record("answer", q["claim"], q["key"], body, q["replaces"], by)
        return dict(rec, ref=q["ref"])

    def sign(self, cid: str, relation: str = "author", minutes: int | None = None, note: str = "",
             by: str | None = None) -> dict:
        claim = self.claim(cid)
        st = self.state(claim)
        if st["blockers"]:
            raise CribrateError("cannot sign yet:\n  " + "\n  ".join(st["blockers"]))
        body = dict(relation=relation, covers=st["covers"], statement=sha(norm(claim.statement)),
                    checks={i: s["subject"] for i, s in st["checks"].items()})
        if minutes is not None:
            body["minutes"] = int(minutes)
        if note:
            body["note"] = note
        old = [r["id"] for r in self.store.all(cid) if r.get("kind") == "signature" and not r.get("corrupt")
               and self.who(r)["ok"] and self.who(r)["name"] == self._my_name(by)]
        return self._person_record("signature", cid, st["digest"], body, old, by)

    def _my_name(self, by: str | None) -> str:
        ident = signing.identity()
        if self.signers is not None and ident.get("key"):
            try:
                pub = Path(ident["key"] + ".pub")
                fp = signing.fingerprint(signing.public_blob(pub.read_text(encoding="utf-8"))) if pub.exists() else ""
            except signing.SigningError:
                fp = ""
            if fp in self.signers:
                return self.signers[fp]["name"]
        return (by or ident.get("name") or "").strip()

    def retract(self, cid: str, by: str | None = None) -> dict:
        """Withdraw your own signature from a claim."""
        st = self.state(self.claim(cid))
        me = self._my_name(by)
        mine = [s["record"] for s in st["signed"] + st["lapsed"] if s["name"] == me]
        if not mine:
            raise CribrateError(f"`{cid}` carries no signature by {me or 'you'}")
        return self._person_record("signature", cid, st["digest"], dict(retracted=True),
                                   [r["id"] for r in mine], by)

    def human_minutes(self, claim: Claim) -> float:
        st = self.state(claim)
        todo = sum(q.get("minutes", 2) for q in st["questions"] if q["state"] in ("open", UNSURE))
        # a reading that has not been run yet is still time the person owes
        todo += sum(c.get("minutes", 10) for c in claim.checks
                    if c["type"] == "reading" and st["checks"][c["id"]]["status"] in ("pending", "out of date"))
        return todo + (0 if st["stage"] == "signed" else 3)

    def time_spent(self, claim: Claim) -> dict:
        """The time recorded for a claim, from its records only (see docs/time.md).

        Person: the `seconds` of every answer that counts, superseded ones
        included, split into readings and other questions; the `minutes` a
        signer or auditor stated.  Machine: the `seconds` of the results the
        claim's state rests on, by check type, and of every result ever
        recorded.  Nothing is estimated except `minutes_left`."""
        st = self.state(claim)
        types = {c["id"]: c["type"] for c in claim.checks}
        good = [r for r in self.store.all(claim.id) if not r.get("corrupt") and r.get("schema") == SCHEMA]
        people = [r for r in good if r["kind"] != "result" and self.who(r)["ok"]]
        answers = [r for r in people if r["kind"] == "answer"]
        timed = [r for r in answers if isinstance(r["body"].get("seconds"), (int, float))]
        reading = sum(r["body"]["seconds"] for r in timed if types.get(r["body"].get("check")) == "reading")
        signatures = [r for r in people if r["kind"] == "signature" and not r["body"].get("retracted")]
        audits = [r for r in people if r["kind"] == "audit"]
        by_type: dict[str, float] = {}
        for cid, s in st["checks"].items():
            for r in s["results"]:
                by_type[types[cid]] = by_type.get(types[cid], 0.0) + float(r["body"].get("seconds") or 0)
        runs = [r for r in good if r["kind"] == "result"]
        errors = [r for r in runs if r["body"].get("status") == "error"]
        checks = dict(total=len(st["checks"]), settled_by_machine=0, settled_with_a_person=0,
                      waiting_for_a_person=0, not_settled=0)
        for s in st["checks"].values():
            key = ("settled_with_a_person" if s["questions"] else "settled_by_machine") if s["status"] == "pass" \
                else "waiting_for_a_person" if s["status"] == "ask" else "not_settled"
            checks[key] += 1
        qs = st["questions"]
        questions = dict(total=len(qs), decided=sum(q["state"] in (YES, NO) for q in qs),
                         unsure=sum(q["state"] == UNSURE for q in qs),
                         conflict=sum(q["state"] == "conflict" for q in qs),
                         open=sum(q["state"] == "open" for q in qs))
        questions["reached_a_person"] = questions["total"] - questions["open"]
        return dict(
            id=claim.id, stage=st["stage"], checks=checks, questions=questions,
            person=dict(answer_seconds=sum(r["body"]["seconds"] for r in timed), reading_seconds=reading,
                        question_seconds=sum(r["body"]["seconds"] for r in timed) - reading,
                        answers=len(answers), answers_untimed=len(answers) - len(timed),
                        signing_minutes=sum(r["body"].get("minutes") or 0 for r in signatures),
                        signatures=len(signatures),
                        signatures_untimed=sum(r["body"].get("minutes") is None for r in signatures),
                        audit_minutes=sum(r["body"].get("minutes") or 0 for r in audits), audits=len(audits),
                        minutes_left=self.human_minutes(claim)),
            machine=dict(seconds=round(sum(by_type.values()), 1),
                         seconds_by_type={k: round(v, 1) for k, v in sorted(by_type.items())},
                         results=sum(len(s["results"]) for s in st["checks"].values()),
                         seconds_all_runs=round(sum(float(r["body"].get("seconds") or 0) for r in runs), 1),
                         runs=len(runs),
                         error_seconds=round(sum(float(r["body"].get("seconds") or 0) for r in errors), 1),
                         errors=len(errors)))

    def time_report(self) -> dict:
        """`time_spent` for every claim, and the sums (see docs/time.md)."""
        claims = [self.time_spent(c) for c in self.claims.values()]

        def add(parts: list[dict]) -> dict:
            out: dict = {}
            for part in parts:
                for k, v in part.items():
                    if isinstance(v, dict):
                        out[k] = add([out.get(k, {}), v])
                    else:
                        out[k] = round(out.get(k, 0) + v, 1) if isinstance(v, float) else out.get(k, 0) + v
            return out

        total = add([{k: v for k, v in c.items() if k not in ("id", "stage")} for c in claims])
        return dict(schema=1, claims=claims, total=total or add([dict(checks={}, questions={}, person={}, machine={})]))

    def violations(self) -> list[str]:
        out = list(self.errors)
        for c in self.claims.values():
            st = self.state(c)
            out += [f"{c.id}: {p}" for p in st["problems"]]
            for cid, s in st["checks"].items():
                if s["status"] in ("fail", "vacuous", "missing", "out of date", "error"):
                    out.append(f"{c.id}: check `{cid}` {PROSE[s['status']]} ({s['summary']})")
            if c.public and st["stage"] != "signed":
                out.append(f"{c.id}: public but not signed (it is {st['stage']})")
        return out

    # ------------------------------- audits -------------------------------

    def audits(self) -> list[dict]:
        return [dict(claim=c.id, agree=r["body"]["agree"], subject=r["subject"], name=self.who(r)["name"])
                for c in self.claims.values() for r in self.state(c)["audits"]]

    def add_audit(self, cid: str, agree: bool, minutes: int | None = None, note: str = "",
                  by: str | None = None) -> dict:
        st = self.state(self.claim(cid))
        if st["stage"] != "signed":
            raise CribrateError("only a signed claim can be audited")
        body = dict(agree=bool(agree))
        if minutes is not None:
            body["minutes"] = int(minutes)
        if note:
            body["note"] = note
        return self._person_record("audit", cid, st["digest"], body, [], by)
