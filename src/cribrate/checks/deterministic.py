"""Checks whose verdict does not depend on any model.

Each check also tests itself where it can: a check that would have passed
on deliberately broken input is reported as *vacuous* and establishes
nothing.
"""

from __future__ import annotations

import ast
import copy
import csv
import json
import math
import os
import random
import re
import shutil
import statistics
import tempfile
import types
from pathlib import Path

from .. import canonical, mutate, proc
from ..model import CribrateError, norm, question, sha

SKIP = {".git", ".cribrate", ".lake", ".venv", "node_modules", "__pycache__", ".pytest_cache"}


def clean_env() -> dict:
    """The environment handed to project commands (see `proc.child_env`)."""
    return proc.child_env()


def sh(project, cmd, cwd: str | None = None, timeout: int = 600, root: Path | None = None,
       shell: str | None = None, spec: dict | None = None) -> proc.Result:
    """Run a check's command in the project (or in the scratch copy `root`).

    `cmd` is an argv list, or a string run by `shell` (bash, sh, pwsh or
    cmd).  A string without `shell` runs with bash, after the project's
    `setup:` lines, exactly as in cribrate 0.1.  The launcher (an argv
    prefix such as ["uv", "run"]) goes before either: the check's own
    `launcher:` if `spec` has one, else the project's.  The environment is
    cribrate's scrubbed one with the project's and then the check's `env:`
    applied (see `Project.settings`)."""
    launcher, changes = project.settings(spec)
    try:
        command = proc.command_argv(cmd, shell=shell, setup=project.config.get("setup"), launcher=launcher)
        return proc.run(command, cwd=(root or project.root) / (cwd or "."), timeout=timeout,
                        env=proc.child_env(changes=changes))
    except proc.ProcError as e:
        raise CribrateError(str(e)) from None


def git(project, *args: str) -> proc.Result:
    """git in the project, output decoded as UTF-8; returncode 127 if git is not installed."""
    return proc.git(list(args), project.root)


def tail(r, n=6) -> str:
    return "\n".join((r.stdout + "\n" + r.stderr).strip().splitlines()[-n:])


def specs(items) -> list[dict]:
    return [{"path": f} if isinstance(f, str) else dict(f) for f in (items or [])]


def number(x):
    if isinstance(x, (int, float)):
        return x
    for cast in (int, float):
        try:
            return cast(x)
        except (TypeError, ValueError):
            pass
    return x


def close(a, b, tol: float) -> bool:
    a, b = number(a), number(b)
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return math.isclose(a, b, rel_tol=tol, abs_tol=tol) if tol else a == b
    return norm(a) == norm(b)


def read(path: Path) -> str:
    """A project file as text: UTF-8 whatever the locale."""
    return Path(path).read_text(encoding="utf-8")


def load_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as fh:
        return [{k: number(v) for k, v in row.items()} for row in csv.DictReader(fh)]


LONG_PREFIX = "\\\\?\\"          # the four characters \\?\


def long_path(path) -> str:
    """`path` in a form the OS accepts however long it is: on Windows an
    absolute path with the extended-length prefix (\\\\?\\), so that paths
    beyond MAX_PATH (260 characters) work; elsewhere unchanged."""
    if os.name != "nt":
        return str(path)
    full = os.path.abspath(str(path))
    if full.startswith(LONG_PREFIX):
        return full
    if full.startswith("\\\\"):                          # a UNC path: \\server\share
        return LONG_PREFIX + "UNC\\" + full[2:]
    return LONG_PREFIX + full


def copy_file(src: Path, dst: Path) -> None:
    """Copy one file with its times, creating parent folders; long paths work on Windows."""
    os.makedirs(long_path(Path(dst).parent), exist_ok=True)
    shutil.copy2(long_path(src), long_path(dst))


def all_files(top: Path) -> list[str]:
    """Every file below `top` as a sorted list of /-separated relative paths,
    skipping the folders in SKIP.  Symbolic links to files and folders are
    followed (their content is copied), as `shutil.copytree(symlinks=False)`
    did in 0.1; a link back to a folder it is inside of is not followed."""
    out = []
    base = long_path(top)
    for here, dirs, files in os.walk(base, followlinks=True):
        rel = os.path.relpath(here, base)
        parts = [] if rel == "." else Path(rel).parts
        above = {os.path.realpath(os.path.join(base, *parts[:i])) for i in range(len(parts))}
        if os.path.realpath(here) in above:          # a cycle through a link
            dirs[:] = []
            continue
        dirs[:] = sorted(d for d in dirs if d not in SKIP)
        out += [f if rel == "." else Path(rel, f).as_posix() for f in files]
    return sorted(out)


def _named_ignored(project) -> list[str]:
    """Files under `ignore:` that a check names all the same (they are its inputs)."""
    skip = project.ignored()
    if not skip:
        return []
    from . import HANDLERS
    out = set()
    for c in project.claims.values():
        for chk in c.checks:
            h = HANDLERS[chk["type"]]
            pats = list(h.inputs(chk) if getattr(h, "inputs", None) else []) + list(c.artifacts)
            try:
                out |= {f.relative_to(project.root).as_posix() for f in project.files([p.rstrip("?") + "?" for p in pats])}
            except CribrateError:
                continue
    return sorted(out & skip)


def scratch_copy(project):
    """A private copy of the project to run in: the files git knows about
    (tracked, or untracked and not ignored), helper files under cribrate's
    directory included, less the paths `ignore:` says are never inputs,
    plus cribrate.yml and the claim files (not the records); the whole
    directory when this is not a git repository.  cribrate's own copy
    routine, not shutil.copytree, so long paths work on Windows.

    TODO(v0.2b, design 4.6): inside git, `git worktree add --detach` plus
    the untracked files would be much faster on NTFS than copying."""
    tmp = tempfile.mkdtemp(prefix="cribrate-")
    root = Path(tmp) / "p"
    root.mkdir()
    if git(project, "rev-parse", "--is-inside-work-tree").returncode != 0:
        for n in all_files(project.root):
            copy_file(project.root / n, root / n)
        return tmp, root
    names = project.inputs_tree() + _named_ignored(project) + [p.relative_to(project.root).as_posix()
                              for p in [project.root / "cribrate.yml", *project.claims_dir.glob("*.yml")]]
    for n in names:
        src = project.root / n
        if src.is_file() and not src.is_symlink():
            copy_file(src, root / n)
    return tmp, root


# ------------------------------- command ---------------------------------

def render_status(res: dict) -> str:
    return {"vacuous": "COULD NOT FAIL", "ask": "ASK"}.get(res.get("status"), str(res.get("status", "")).upper())


def command(project, claim, spec):
    """run: a shell command; passes when it exits 0 (and its output matches
    `expect`, if given).  mutate: files whose every single-token variant is
    then tried: a variant the command does not notice is a line that the
    command does not really check, and is put to a person."""
    timeout = int(spec.get("timeout", 600))
    shell = spec.get("shell")
    shown = proc.describe(spec["run"])
    r = sh(project, spec["run"], spec.get("cwd"), timeout, shell=shell, spec=spec)
    ok = r.returncode == 0 and (not spec.get("expect") or re.search(spec["expect"], r.stdout))
    if not ok:
        return dict(status="fail", summary=f"`{shown}` exited {r.returncode}"
                    + ("" if r.returncode else ", output did not match `expect`"), details=tail(r))
    if not spec.get("mutate"):
        return dict(status="pass", summary=f"`{shown}` exited 0",
                    notes=["How much this command really checks was not measured (no `mutate`)."])
    pool = []
    for t in specs(spec["mutate"]):
        text = read(project.root / t["path"])
        pool += mutate.mutants(t["path"], text, tuple(t["lines"]) if t.get("lines") else None)
    if not pool:
        raise CribrateError("nothing to mutate in the listed files")
    chosen = mutate.choose(pool, int(spec["max"]), claim.id) if spec.get("max") else pool
    from . import HANDLERS
    others = [c for c in claim.checks if c["type"] in ("values", "differential") and spec.get("cross", True)]
    tmp, root = scratch_copy(project)
    scratch = type(project)(root)
    survivors, cross = [], 0

    def passes():
        r = sh(project, spec["run"], spec.get("cwd"), timeout, root, shell=shell, spec=spec)
        return r.returncode == 0 and (not spec.get("expect") or bool(re.search(spec["expect"], r.stdout))), r

    try:
        # The copy must behave like the original before any variant is tried;
        # otherwise a broken copy would make every variant look detected.
        ok, r = passes()
        if not ok:
            raise CribrateError("the command fails in a clean copy of the project (files git does not know "
                                f"about, and paths under `ignore:`, are not copied): {tail(r, 3)}")
        for other in others:
            got = HANDLERS[other["type"]](scratch, claim, other)
            if got["status"] != "pass":
                raise CribrateError(
                    f"check `{other['id']}` does not pass in a clean copy of the project "
                    f"({render_status(got)}: {got.get('summary', '')}), so a variant it noticed could not be told "
                    f"from the failure it already has. Make `{other['id']}` pass first: correct the text, or, for "
                    "a known error in a text that must not change (a pre-registered file), bind the value to an "
                    "errata file and leave the frozen number unbound (docs/checks.md, \"Errata\"). Or set "
                    f"`cross: false` on `{spec['id']}` to vary the code against the command alone (printed on "
                    "the brief).")
        for m in chosen:
            f = root / m.path
            original = f.read_bytes()
            try:
                f.write_bytes(m.apply(original.decode()).encode())
                alive, _ = passes()
                if alive:
                    for other in others:
                        # These passed in this same copy before the variant was written, so
                        # a failure, or the program under test crashing (CribrateError), is
                        # the variant's doing.  Any other exception is an error of the run
                        # and propagates: it is never counted as a detection.
                        try:
                            noticed = HANDLERS[other["type"]](scratch, claim, other)["status"] == "fail"
                        except CribrateError:
                            noticed = True
                        if noticed:
                            alive = False
                            cross += 1
                            break
            finally:
                f.write_bytes(original)
            if alive:
                survivors.append(m)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    by_line = {}
    for m in survivors:
        by_line.setdefault((m.path, m.line), []).append(m)
    questions = []
    for (path, no), ms in by_line.items():
        line = read(project.root / path).split("\n")[no - 1]
        variants = [line[:m.col] + m.new + line[m.col + len(m.old):] for m in ms]
        questions.append(question(
            f"{path}|{line.strip()}",
            f"Nothing that was run tells this line of {path} from the variants shown. "
            f"Is the difference harmless for the claim? If it matters, add a test that tells them apart.",
            f"{path}, line {no}\nas written:  " + line.strip() + "".join(f"\nalso passes: {v.strip()}" for v in variants),
            1 + 0.5 * len(ms), answers=("harmless", "matters"), look=[[path, no]]))
    killed = len(chosen) - len(survivors)
    # A value read from a committed file is the same whatever the code does: it cannot notice a variant.
    static = [(o["id"], sum(1 for v in o["values"] if "run" not in v)) for o in others if o["type"] == "values"]
    static = [(i, n) for i, n in static if n]
    blind = "".join(f"; {n} value binding{'s' * (n != 1)} in `{i}` read{'s' * (n == 1)} a committed file and "
                    "cannot notice a variant" for i, n in static)
    return dict(status="ask" if survivors else "pass",
                summary=f"exited 0; {killed} of {len(chosen)} single-token variants are noticed"
                        + (f" ({cross} only by the claim's other checks)" if cross else "")
                        + (f"; {len(chosen)} of {len(pool)} tried" if len(chosen) < len(pool) else "") + blind,
                notes=[f"Values that `{i}` reads from committed files ({n}) were not recomputed for each variant; "
                       "give them a `run:` that regenerates the number for mutation to use them."
                       for i, n in static],
                questions=questions, mutation=dict(killed=killed, tried=len(chosen), possible=len(pool)))

command.inputs = lambda spec: [t["path"] for t in specs(spec.get("mutate"))] + list(spec.get("files") or [])


# -------------------------------- rerun ----------------------------------

def _same(a: Path, b: Path, tol: float) -> str | None:
    """None if the two files agree, else a description of the first difference."""
    if a.suffix == ".csv":
        ra, rb = load_csv(a), load_csv(b)
        if len(ra) != len(rb):
            return f"{len(ra)} rows committed, {len(rb)} regenerated"
        if ra and rb and set(ra[0]) != set(rb[0]):
            return f"columns differ: committed {sorted(ra[0])}, regenerated {sorted(rb[0])}"
        for i, (x, y) in enumerate(zip(ra, rb)):
            for k in x:
                if k not in y or not close(x[k], y[k], tol):
                    return f"row {i + 1}, column {k}: committed {x[k]}, regenerated {y.get(k)}"
        return None
    if a.suffix == ".json":
        def walk(x, y, where):
            if isinstance(x, dict) and isinstance(y, dict):
                for k in sorted(set(x) | set(y)):
                    if k not in x or k not in y:
                        return f"{where}.{k} is in one file only"
                    d = walk(x[k], y[k], f"{where}.{k}")
                    if d:
                        return d
                return None
            if isinstance(x, list) and isinstance(y, list):
                if len(x) != len(y):
                    return f"{where}: lengths {len(x)} and {len(y)}"
                return next((d for i, (p, q) in enumerate(zip(x, y)) if (d := walk(p, q, f"{where}[{i}]"))), None)
            return None if close(x, y, tol) else f"{where}: committed {x}, regenerated {y}"
        return walk(json.loads(read(a)), json.loads(read(b)), "$")
    return None if a.read_bytes() == b.read_bytes() else "contents differ"


def rerun(project, claim, spec):
    """The committed results come out of the committed code.  run: the
    command that regenerates them; produces: the result files.  The command
    runs in a scratch copy of the project from which those files have been
    deleted, and what it writes is compared with what is committed
    (numbers within `tolerance`, default exact)."""
    tol = float(spec.get("tolerance", 0))
    tmp, root = scratch_copy(project)
    try:
        for f in spec["produces"]:
            try:
                stored = canonical.normalize_path(str(f))
            except canonical.CanonicalError as e:
                raise CribrateError(f"`produces: {f}` leaves the project or is not a project path: {e}") from None
            target = root / stored
            if not target.resolve().is_relative_to(Path(root).resolve()):
                raise CribrateError(f"`produces: {f}` leaves the project")
            target.unlink(missing_ok=True)
        r = sh(project, spec["run"], spec.get("cwd"), int(spec.get("timeout", 3600)), root, shell=spec.get("shell"),
               spec=spec)
        if r.returncode != 0:
            return dict(status="fail", summary=f"`{proc.describe(spec['run'])}` exited {r.returncode}",
                        details=tail(r))
        diffs = []
        for f in spec["produces"]:
            if not (root / f).exists():
                diffs.append(f"{f}: not written by the command")
            elif (d := _same(project.root / f, root / f, tol)):
                diffs.append(f"{f}: {d}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return dict(status="fail" if diffs else "pass",
                summary="; ".join(diffs) if diffs else
                f"{len(spec['produces'])} result file(s) regenerated from scratch and equal"
                + (f" within {tol}" if tol else ""),
                notes=["Same machine and environment; this is not an independent reproduction."])

rerun.inputs = lambda spec: list(spec["produces"]) + list(spec.get("files") or [])


# -------------------------------- values ---------------------------------

def key_path(key) -> list[str]:
    """The segments of a `key:`.  One that starts with `/` is an RFC 6901
    JSON Pointer (`/fits/0.1/a`: segments split at `/`, `~1` for a `/` and
    `~0` for a `~` inside one), so keys that contain dots can be addressed;
    otherwise the key is split at dots (`window_lemma.ell_1.M`), as before."""
    key = str(key)
    if key.startswith("/"):
        return [s.replace("~1", "/").replace("~0", "~") for s in key[1:].split("/")]
    return key.split(".")


def json_at(data, key, where: str = ""):
    """The value at `key` (see `key_path`) in parsed JSON; a list index is a number."""
    for seg in key_path(key):
        try:
            data = data[int(seg)] if isinstance(data, list) else data[seg]
        except (KeyError, IndexError, ValueError, TypeError):
            raise CribrateError(f"{where}no value at `{key}` (`{seg}` is not there)") from None
    return data


def _lookup(project, v, spec: dict | None = None):
    if "run" in v:
        r = sh(project, v["run"], v.get("cwd"), int(v.get("timeout", 600)), shell=v.get("shell"), spec=spec)
        if r.returncode != 0:
            raise CribrateError(f"`{proc.describe(v['run'])}` exited {r.returncode}: {tail(r, 2)}")
        raw = r.stdout.strip().splitlines()[-1].strip() if r.stdout.strip() else ""
    elif "json" in v:
        raw = json_at(json.loads(read(project.root / v["json"])), v["key"], f"{v['json']}: ")
    elif "csv" in v:
        hits = [r for r in load_csv(project.root / v["csv"])
                if all(r.get(k) == val for k, val in (v.get("where") or {}).items())]
        if len(hits) != 1:
            raise CribrateError(f"{v['csv']}: `where` selects {len(hits)} rows, need exactly 1")
        raw = hits[0][v["column"]]
    else:
        raise CribrateError("a value needs `run`, `json` or `csv`")
    return number(raw)


# How a formatted number may be written in LaTeX source.
_TEX_SEP = r"(?:,|\{,\}|\\,|\{\\,\}|~|\\thinspace\b\s*|\\ |\\;|\\:)"      # thousands separators
_TEX_PART = {".": r"(?:\.|\{\.\})", "%": r"\\?%", "-": r"(?:-|−|\\textminus\b\s*|\{-\})", "−": r"(?:-|−|\\textminus\b\s*)"}
_SEP_CHARS = ", \u2009\u202f"
# Not part of a longer number: no digit, and no separator or decimal point followed by a digit, on either side.
_BEFORE = r"(?<!\d)(?<!\d[.,])(?<!\d\{,\})(?<!\d\{\.\})(?<!\d\\,)(?<!\d~)"
_AFTER = r"(?!\d)(?![.,~]\d)(?!\{[.,]\}\d)(?!\\,\d)"


def tex_number(text: str) -> re.Pattern:
    """A pattern for the LaTeX renderings of a formatted number: `{,}`,
    `\\,`, `~` or `\\thinspace` as thousands separators, `{.}` as the
    decimal point, `\\%`, a math or `\\textminus` minus, and `\\num{...}`
    (siunitx) with or without separators.  `$...$` around it needs nothing:
    the number is found inside."""
    def piece(i: int, ch: str, sep: str) -> str:
        between = 0 < i < len(text) - 1 and text[i - 1].isdigit() and text[i + 1].isdigit()
        if ch in _SEP_CHARS and between:
            return sep
        return _TEX_PART.get(ch) or re.escape(ch)

    main = "".join(piece(i, ch, _TEX_SEP) for i, ch in enumerate(text))
    digits = "".join(piece(i, ch, f"(?:{_TEX_SEP}|\\s)?") for i, ch in enumerate(text) if ch != "%")
    pre = _BEFORE if text[:1].isdigit() else ""
    post = _AFTER if text[-1:].isdigit() or text[-1:] == "%" else ""
    num = r"\\num\s*(?:\[[^\]]*\])?\s*\{\s*" + digits + r"\s*\}" + (r"\s*\\?%" if text.endswith("%") else "")
    return re.compile(f"{num}|{pre}{main}{post}")


def tex_uncomment(body: str) -> str:
    """LaTeX source without its comments (an unescaped % to the end of the line)."""
    return re.sub(r"(?<!\\)%.*", "", body)


# Scientific notation: 2.2e-15, 2.2E-15, 2.2\times10^{-15}, 2.2 \cdot 10^{-15}, 2.2×10^-15.
_MINUS = r"(?:-|−|\\textminus\s*|\{-\})"
_TIMES = r"(?:\\times|\\cdot|×|·)"
_SCI_TEXT = re.compile(r"\s*([+\-−]?\d+(?:\.\d+)?)\s*(?:[eE]\s*([+\-−]?\d+)|" + _TIMES
                       + r"\s*\{?\s*10\s*\}?\s*\^\s*(?:\{\s*([+\-−]?\s*\d+)\s*\}|([+\-−]?\d+)))\s*")
_SUPER = str.maketrans("0123456789-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁻")


def sci_parts(text: str) -> tuple[str, int] | None:
    """(mantissa, exponent) if `text` is a number in scientific notation, else None."""
    m = _SCI_TEXT.fullmatch(str(text).replace("$", ""))
    if not m:
        return None
    exp = next(g for g in m.groups()[1:] if g is not None)
    return m.group(1).replace("−", "-").lstrip("+"), int(exp.replace("−", "-").replace(" ", ""))


def same_number(got: str, text: str) -> bool:
    """The recomputed value, formatted, says what the text says: the same
    string, or the same mantissa and exponent in another scientific
    notation (`format: "{:.1e}"` gives 2.2e-15, the text writes
    2.2\\times10^{-15})."""
    if got == text:
        return True
    a, b = sci_parts(got), sci_parts(text)
    return a is not None and a == b


def sci_pattern(mantissa: str, exp: int) -> re.Pattern:
    """Every rendering of mantissa x 10^exp: e-notation, `\\times` or `\\cdot`
    10^{...} (braced or not), `×10⁻¹⁵`, and inside `\\num{...}`; never
    inside a longer number."""
    neg = mantissa.startswith("-")
    m = (_MINUS if neg else "") + "".join(_TEX_PART.get(ch) or re.escape(ch) for ch in mantissa.lstrip("-"))
    digits = str(abs(exp))
    sign = _MINUS if exp < 0 else r"\+?"
    e_form = r"\s*[eE]\s*" + (r"(?:-|−)" if exp < 0 else r"\+?") + "0*" + digits
    power = (r"\s*" + _TIMES + r"\s*\{?\s*10\s*\}?\s*\^\s*(?:\{\s*" + sign + r"\s*0*" + digits + r"\s*\}|"
             + sign + "0*" + digits + ")")
    sup = (r"\s*" + _TIMES + r"\s*10" + ("⁻" if exp < 0 else "⁺?") + re.escape(digits.translate(_SUPER)))
    return re.compile(_BEFORE + m + "(?:" + "|".join([e_form, power, sup]) + r")(?![\d⁰¹²³⁴⁵⁶⁷⁸⁹])")


# Math in Markdown: $...$, $$...$$, \(...\) and \[...\].
_MATH = re.compile(r"\$\$(.+?)\$\$|(?<![\\$])\$(?!\s)([^$\n]+?)(?<![\\\s])\$|\\\((.+?)\\\)|\\\[(.+?)\\\]", re.S)


def math_spans(text: str) -> list[str]:
    """The math in a Markdown (or plain) text, where numbers are written as in LaTeX."""
    return [next(g for g in m.groups() if g is not None) for m in _MATH.finditer(text)]


def number_counter(text: str, tex: bool):
    """A function counting the occurrences of the quoted `text` in a piece of
    a file.  In LaTeX source (`tex`), as LaTeX writes the number
    (`tex_number`).  Elsewhere `text` literally, as in cribrate 0.1, and in
    addition the LaTeX renderings inside math spans (`$1{,}304$` in a
    Markdown file).  A number in scientific notation is found in any of its
    renderings (`sci_pattern`) in every file."""
    sci = sci_parts(text)
    pat = sci_pattern(*sci) if sci else tex_number(text)
    if tex:
        return lambda s: sum(1 for _ in pat.finditer(s))

    def count(s: str) -> int:
        n = s.count(text)
        for span in ([s] if sci else math_spans(s)):
            n += sum(1 for m in pat.finditer(span) if text not in m.group(0))
        return n
    return count


def values(project, claim, spec):
    """Every number quoted in the text is recomputed.  values: [{text,
    run | json+key | csv+where+column, format, in: [files], near}].  The
    formatted recomputed value must equal `text`, and `text` must occur in
    the statement (or in every file under `in`), in a paragraph that also
    contains `near` when that is given.  A quoted string too short to be
    found unambiguously, with no `near`, makes the check vacuous.

    In a `.tex` file `text` is matched as LaTeX writes it (see
    `tex_number`): `1,304` is found as `1{,}304`, `1\\,304`, `1~304`,
    `$1{,}304$` or `\\num{1304}`, never inside a longer number, and not in
    comments; in other files (Markdown) the same inside math spans, and
    literally elsewhere.  A number in scientific notation matches in any
    of its notations (see `number_counter`)."""
    bad, vacuous, lines = [], [], []
    for v in spec["values"]:
        value = _lookup(project, v, spec)
        try:
            got = v.get("format", "{}").format(value)
        except (ValueError, TypeError, IndexError, KeyError) as e:
            # e.g. a program that printed text where a number was expected
            raise CribrateError(f"cannot format {value!r} with `{v.get('format', '{}')}`: {e}") from None
        text, near = str(v["text"]), v.get("near")
        lines.append(f"{text} <- recomputed {got}")
        if not same_number(got, text):
            bad.append(f"the text says {text}, recomputed {got}")
            continue
        places = {"the statement": claim.statement} if v.get("in") is None else \
            {f: read(project.root / f) for f in v["in"]}
        for name, body in places.items():
            tex = name.lower().endswith(".tex")
            if tex:                                     # LaTeX source: `1{,}304`, `$0.207$`, `\num{1304}`
                body = tex_uncomment(body)
            count = number_counter(text, tex)
            paras = [p for p in re.split(r"\n\s*\n", body) if count(p)]
            if not paras:
                bad.append(f"{text} does not occur in {name}")
            elif near and not any(near.lower() in norm(p).lower() for p in paras):
                bad.append(f"{text} occurs in {name}, but not near “{near}”")
            elif not near and len(re.sub(r"\D", "", text)) < 3 and count(body) > 1:
                vacuous.append(f"{text} occurs {count(body)} times in {name}; give `near`")
    status = "fail" if bad else "vacuous" if vacuous else "pass"
    return dict(status=status, summary="; ".join(bad or vacuous) or f"{len(lines)} quoted value(s) recomputed and equal",
                details="\n".join(lines))

values.inputs = lambda spec: [f for v in spec["values"] for f in (v.get("in") or [])] + \
    [v[k] for v in spec["values"] for k in ("json", "csv") if k in v] + list(spec.get("files") or [])


# --------------------------------- rule ----------------------------------

SAFE = dict(any=any, all=all, sum=sum, min=min, max=max, len=len, abs=abs, sorted=sorted, round=round,
            float=float, int=int, range=range, zip=zip, enumerate=enumerate, set=set, math=math,
            mean=statistics.mean, stdev=statistics.stdev, sqrt=math.sqrt, log=math.log)
# `math.NAME`: the math module's functions and constants, all pure.
MATH = {n: getattr(math, n) for n in dir(math) if not n.startswith("_")}
# Methods that may be called on text (and only on text) in a rule.
STR_METHODS = {"startswith", "endswith", "lower", "upper", "strip", "split", "replace", "count", "find"}
_STR_CALL = "_cribrate_text_method"         # not a name a rule can write: unknown names are refused first


def _text_method(obj, name, *args, **kwargs):
    if not isinstance(obj, str):
        raise CribrateError(f"rule: .{name}() applies only to text, not to {type(obj).__name__}")
    return getattr(obj, name)(*args, **kwargs)


_ALLOWED_NODES = (
    ast.Expression, ast.BoolOp, ast.And, ast.Or, ast.UnaryOp, ast.Not, ast.USub, ast.UAdd, ast.BinOp, ast.Add,
    ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow, ast.Compare, ast.Eq, ast.NotEq, ast.Lt, ast.LtE,
    ast.Gt, ast.GtE, ast.In, ast.NotIn, ast.Call, ast.Name, ast.Load, ast.Store, ast.Constant, ast.Subscript,
    ast.Slice, ast.Index if hasattr(ast, "Index") else ast.Slice, ast.List, ast.Tuple, ast.Set, ast.Dict,
    ast.GeneratorExp, ast.ListComp, ast.SetComp, ast.DictComp, ast.comprehension, ast.IfExp, ast.keyword,
    ast.Attribute,
)


class _TextMethods(ast.NodeTransformer):
    """`x.startswith(a)` becomes `_cribrate_text_method(x, 'startswith', a)`, which refuses anything but text."""

    def visit_Call(self, node):
        self.generic_visit(node)
        f = node.func
        if isinstance(f, ast.Attribute) and not (isinstance(f.value, ast.Name) and f.value.id == "math"):
            return ast.copy_location(ast.Call(func=ast.Name(_STR_CALL, ast.Load()),
                                              args=[f.value, ast.Constant(f.attr), *node.args],
                                              keywords=node.keywords), node)
        return node


def compile_rule(expr: str, names: set):
    """A rule expression is arithmetic, comparisons, indexing, comprehensions
    and calls to a fixed set of functions over the named data: the
    functions in SAFE, the math module's (`math.log2(x)`, `math.pi`), and
    the text methods in STR_METHODS (`r['method'].startswith('lattice')`),
    which refuse to run on anything but text.  No other attribute, no name
    beginning with `_`, no lambda, no import, no names beyond the data, the
    functions and the comprehension variables: so a claim file cannot run
    arbitrary code."""
    tree = ast.parse(expr, mode="eval")
    bound = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
    called = {id(n.func) for n in ast.walk(tree) if isinstance(n, ast.Call)}
    math_bases = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Attribute)
                  and isinstance(n.value, ast.Name) and n.value.id == "math"}
    functions = sorted(set(SAFE) - {"math"})
    usage = (f"only {', '.join(functions)}, math.NAME and the text methods {', '.join(sorted(STR_METHODS))} "
             "may be called")
    for node in ast.walk(tree):
        if not isinstance(node, _ALLOWED_NODES):
            raise CribrateError(f"rule `{expr}`: {type(node).__name__} is not allowed in a rule")
        if isinstance(node, ast.Attribute):
            if node.attr.startswith("_"):
                raise CribrateError(f"rule `{expr}`: `.{node.attr}` is not allowed in a rule")
            if id(node.value) in math_bases:
                if node.attr not in MATH:
                    raise CribrateError(f"rule `{expr}`: the math module has no `{node.attr}`")
            elif id(node) not in called or node.attr not in STR_METHODS:
                raise CribrateError(f"rule `{expr}`: `.{node.attr}` is not allowed; {usage}")
        if isinstance(node, ast.Name):
            if node.id == "math" and id(node) not in math_bases and "math" not in names:
                raise CribrateError(f"rule `{expr}`: use the math module as math.NAME")
            if node.id != "math" and node.id not in names | bound | set(SAFE):
                raise CribrateError(f"rule `{expr}`: unknown name `{node.id}`")
        if isinstance(node, ast.Call):
            f = node.func
            if not ((isinstance(f, ast.Name) and f.id in SAFE and f.id != "math") or isinstance(f, ast.Attribute)):
                raise CribrateError(f"rule `{expr}`: {usage}")
    tree = ast.fix_missing_locations(_TextMethods().visit(tree))
    return compile(tree, "<rule>", "eval")


def rule_eval(code, env: dict):
    """Evaluate a compiled rule over the data `env`."""
    scope = dict({k: v for k, v in SAFE.items() if k != "math"}, math=types.SimpleNamespace(**MATH),
                 **env, __builtins__={})
    scope[_STR_CALL] = _text_method
    return eval(code, scope)


def _verdict(spec, env):
    fired = [r["name"] for r in spec["rules"] if rule_eval(compile_rule(r["when"], set(env)), env)]
    return (fired[0] if fired else spec.get("otherwise", "SURVIVES")), fired


def _numeric(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _leaves(x, path=()):
    """(path, value) for every number in parsed data; a path is a tuple of keys and list indices."""
    if _numeric(x):
        yield path, x
    elif isinstance(x, dict):
        for k, v in x.items():
            yield from _leaves(v, path + (k,))
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from _leaves(v, path + (i,))


def _slots(env: dict) -> dict:
    """The numbers in the data grouped as a self-test perturbs them: by
    key path with every list index taken as `*`, so a column of rows (at
    any depth) is one slot and each key of a JSON object is another."""
    out: dict = {}
    for name, data in env.items():
        for path, _ in _leaves(data):
            pattern = (name,) + tuple("*" if isinstance(p, int) else p for p in path)
            out.setdefault(pattern, []).append((name,) + path)
    return out


def _declared(env: dict, key: str) -> list[tuple]:
    """The concrete paths of the numbers under a self_test `key`: `DATA.PATH`
    or a JSON Pointer `/DATA/PATH`; a list met on the way stands for each of
    its elements unless the segment is an index."""
    segs = key_path(key)
    if segs[0] not in env:
        raise CribrateError(f"self_test: `{key}` names no data; the data are {', '.join(env)}")
    found = []

    def walk(x, rest, path):
        if not rest:
            found.extend(path + p for p, _ in _leaves(x))
        elif isinstance(x, list):
            if rest[0].lstrip("-").isdigit() and -len(x) <= int(rest[0]) < len(x):
                walk(x[int(rest[0])], rest[1:], path + (int(rest[0]) % len(x),))
            else:
                for i, v in enumerate(x):
                    walk(v, rest, path + (i,))
        elif isinstance(x, dict) and rest[0] in x:
            walk(x[rest[0]], rest[1:], path + (rest[0],))

    walk(env[segs[0]], segs[1:], (segs[0],))
    if not found:
        raise CribrateError(f"self_test: there are no numbers at `{key}`")
    return found


def _get(env, path):
    x = env
    for p in path:
        x = x[p]
    return x


def _set(env, path, value):
    x = env
    for p in path[:-1]:
        x = x[p]
    x[path[-1]] = value


def _trials(paths: list[tuple], by: str, env: dict, seed: str):
    """Copies of the data with the numbers at `paths` perturbed: scaled,
    offset, or shuffled among themselves."""
    vals = [_get(env, p) for p in paths]
    if by == "scale":
        variants = [[v * f for v in vals] for f in (0, 0.5, 2, 10, -1)]
    elif by == "offset":
        size = max(abs(v) for v in vals) or 1
        variants = [[v + c * size for v in vals] for c in (-10, -1, -0.5, -0.1, 0.1, 0.5, 1, 10)]
    else:
        if len(vals) < 2:
            raise CribrateError(f"self_test: shuffling needs at least two numbers; {len(vals)} found")
        rnd = random.Random(seed)
        shuffled = list(vals)
        rnd.shuffle(shuffled)
        variants = [vals[::-1], vals[1:] + vals[:1], shuffled]
    for new in variants:
        trial = copy.deepcopy(env)
        for p, v in zip(paths, new):
            _set(trial, p, v)
        yield trial


def rule(project, claim, spec):
    """A pre-registered decision rule, executed.  data: {name: file};
    rules: [{name, when: expression over the data}], the first true one is
    the verdict, else `otherwise`; claimed: the verdict the text reports.
    Passes when the computed verdict equals the claimed one.

    Self-test: the numbers in the data are perturbed, one group at a time,
    and the rule is evaluated again.  First each numeric column of a table
    (a CSV file, or a JSON list of rows) is rescaled, as in cribrate 0.1;
    then every other group of numbers: each key of a JSON object, at any
    depth, with list elements taken together.  If nothing changes the
    verdict, the rule as coded cannot tell outcomes apart on this data and
    the check is vacuous.  A rule that is scale-invariant by construction
    (a ratio within one group) can declare other perturbations,
    `self_test: {perturb: [{key: DATA.PATH, by: scale | offset | shuffle}]}`,
    or a waiver, `self_test: {reason: ...}`, printed on the brief as
    "not self-tested: reason" when nothing reaches another verdict."""
    env = {}
    for name, f in spec["data"].items():
        path = project.root / f
        env[name] = load_csv(path) if f.endswith(".csv") else json.loads(read(path))
    verdict, fired = _verdict(spec, env)
    seen = {verdict}
    tried = {}

    def attempt(trial):
        try:
            seen.add(_verdict(spec, trial)[0])
        except (ZeroDivisionError, ValueError, OverflowError, statistics.StatisticsError):
            pass

    # 1. The columns of each table, rescaled (cribrate 0.1).
    for name, rows in env.items():
        if not (isinstance(rows, list) and rows and isinstance(rows[0], dict)):
            continue
        for col in [k for k, v in rows[0].items() if _numeric(v)]:
            tried[(name, "*", col)] = True
            for factor in (0, 0.5, 2, 10, -1):
                trial = copy.deepcopy(env)
                for row in trial[name]:
                    if isinstance(row.get(col), (int, float)):
                        row[col] = row[col] * factor
                attempt(trial)
    how = "rescaling a column"
    # 2. Every other group of numbers, rescaled.
    if len(seen) < 2:
        for pattern, paths in _slots(env).items():
            if pattern in tried:
                continue
            how = "rescaling the data"
            for trial in _trials(paths, "scale", env, claim.id):
                attempt(trial)
            if len(seen) > 1:
                break
    # 3. The perturbations the claim file declares.
    st = spec.get("self_test") or {}
    for p in st.get("perturb") or []:
        if len(seen) > 1:
            break
        how = "perturbing the data as declared"
        for trial in _trials(_declared(env, p["key"]), p.get("by", "scale"), env, f"{claim.id}/{spec['id']}"):
            attempt(trial)
    detail = f"rules that fired: {', '.join(fired) or 'none'}; verdicts reachable by {how}: {', '.join(sorted(seen))}"
    if verdict != spec["claimed"]:
        return dict(status="fail", summary=f"computed verdict {verdict}, but the text claims {spec['claimed']}", details=detail)
    notes = ["The rule's code is the author's reading of the registered text; "
             "which runs entered the data file is not checked here."]
    if len(seen) < 2:
        if st.get("reason"):
            return dict(status="pass", summary=f"computed verdict {verdict}, as claimed (not self-tested: {st['reason']})",
                        details=detail, notes=notes + [f"The rule was not self-tested: {st['reason']}"])
        return dict(status="vacuous", details=detail,
                    summary=f"the rule returns {verdict} however the data are "
                            + ("perturbed" if st.get("perturb") else "rescaled") + "; as coded it cannot fail")
    return dict(status="pass", summary=f"computed verdict {verdict}, as claimed", details=detail, notes=notes)

rule.inputs = lambda spec: list(spec["data"].values()) + list(spec.get("files") or [])



# ------------------------------- git order -------------------------------

def registered_text(text: str, start: str | None, marker: str | None, whole_if_no_marker: bool) -> str | None:
    """The registered part of a registration file: from the heading `start`
    (the file's beginning if None) up to `marker` (`frozen_until`).  None if
    it is not complete in `text`: the heading is missing, or the marker is
    (when the file as it stands has one; a file without the marker is
    registered whole, as in cribrate 0.1)."""
    i = 0
    if start:
        i = text.find(start)
        if i < 0:
            return None
    if not marker:
        return text[i:]
    j = text.find(marker, i)
    if j < 0:
        return text[i:] if whole_if_no_marker else None
    return text[i:j]


def git_order(project, claim, spec):
    """The rule was fixed before the result existed.  before: the
    registration file; after: [result files]; frozen_until: a marker, and
    from: a heading; the text of `before` from the heading (or the file's
    start) to the marker is the registered text.  The registration is the
    first commit in which that text, as it stands, appears in full; it must
    be unchanged in every later commit, and every result file must be first
    committed after it.  Without frozen_until and from, the registration is
    the file's first commit.  pinned: [code files] that must be unchanged
    since the registration."""
    def run_git(*args):
        r = git(project, *args)
        if r.returncode != 0:
            raise CribrateError(f"git {' '.join(args)}: {r.stderr.strip()}")
        return r.stdout

    def first_commit(f):
        out = run_git("log", "--diff-filter=A", "--format=%H", "--", f).split()
        if not out:
            raise CribrateError(f"{f} has never been committed")
        return out[-1]

    if run_git("rev-parse", "--is-shallow-repository").strip() == "true":
        raise CribrateError("this is a shallow clone: the first commits cannot be determined")
    before, marker, start = spec["before"], spec.get("frozen_until"), spec.get("from")
    created = reg = first_commit(before)
    bad = []
    if marker or start:
        now_text = read(project.root / before)
        whole = bool(marker) and marker not in now_text
        current = registered_text(now_text, start, marker, whole)
        if current is None:
            raise CribrateError(f"{before} has no heading “{start}” (`from`)")
        want, end = norm(current), norm(marker or "")
        history = run_git("log", "--reverse", "--format=%H", "--", before).split()
        blobs = {}
        for c in history:
            r = git(project, "show", f"{c}:{before}")
            blobs[c] = norm(r.stdout) if r.returncode == 0 else None        # None: the file is absent there

        def in_full(text: str) -> bool:
            """The registered text is in `text` in full: at the file's start (or as the
            section starting at `from`), and followed by the marker or by nothing, so
            that neither end can have been cut off since."""
            i = text.find(want) if start else (0 if text.startswith(want) else -1)
            while i >= 0:
                rest = text[i + len(want):].lstrip()
                if not rest or (end and rest.startswith(end)):
                    return True
                i = text.find(want, i + 1) if start else -1
            return False
        matches = [c for c in history if blobs[c] is not None and in_full(blobs[c])]
        if not matches:
            return dict(status="fail", summary="the registered text as it stands is in no commit; commit it",
                        notes=[])
        reg = matches[0]
        # A commit that deletes the file does not edit the registered text; one that changes it does.
        edits = [c for c in history[history.index(reg) + 1:] if blobs[c] is not None and c not in matches]
        if edits:
            bad.append(f"the registered text was edited after registration at {reg[:8]} "
                       f"(in {', '.join(c[:8] for c in edits[:3])}{' and more' if len(edits) > 3 else ''})")
    for f in spec["after"]:
        res = first_commit(f)
        anc = git(project, "merge-base", "--is-ancestor", reg, res)
        if res == reg or anc.returncode != 0:
            if reg != created:
                bad.append(f"the registered text was edited after registration: as it stands it first appears in "
                           f"full at {reg[:8]}, but {f} was first committed at or before that")
            else:
                bad.append(f"{f} was first committed at or before the registration")
    for f in spec.get("pinned") or []:
        if run_git("diff", "--stat", reg, "--", f).strip():
            bad.append(f"{f} changed after the registration")
    if run_git("status", "--porcelain", "--", before, *spec["after"]).strip():
        bad.append("uncommitted changes in the registration or result files")
    where = f" (the first commit with the registered text in full; {before} was created at {created[:8]})" \
        if reg != created else ""
    return dict(status="fail" if bad else "pass",
                summary="; ".join(bad) if bad else f"registered at {reg[:8]}{where}, before every result file"
                        + (", registered text unchanged" if marker or start else ""),
                notes=["This shows commit order in a repository the author controls, not wall-clock time. "
                       "Push or timestamp the registration commit externally to make it binding."])

git_order.inputs = lambda spec: [spec["before"], *spec["after"], *(spec.get("pinned") or [])]


def _history(project, spec):
    """The commits the verdict rests on: rewrite the history and an earlier pass no longer counts."""
    return git(project, "log", "--format=%H", "--", spec["before"], *spec["after"]).stdout


git_order.extra = _history


# --------------------------------- quote ---------------------------------

def quote(project, claim, spec):
    """quotes: [{text, in: file}].  Each quotation occurs word for word."""
    missing = [q for q in spec["quotes"] if norm(q["text"]) not in norm(read(project.root / q["in"]))]
    short = [q for q in spec["quotes"] if len(norm(q["text"]).split()) < 5]
    if missing:
        return dict(status="fail", summary=f"{len(missing)} quotation(s) not found: "
                    + "; ".join(f"“{q['text'][:50]}” in {q['in']}" for q in missing))
    if short:
        return dict(status="vacuous", summary=f"{len(short)} quotation(s) are under five words and prove nothing")
    return dict(status="pass", summary=f"{len(spec['quotes'])} quotation(s) found word for word")

quote.inputs = lambda spec: [q["in"] for q in spec["quotes"]]


# ------------------------------ differential -----------------------------

def differential(project, claim, spec):
    """Two implementations written independently agree.  reference and
    candidate: command templates containing {input}; inputs: a list.  The
    last line of each output is compared (numbers within `tolerance`).
    `independent`: one sentence on who wrote the reference and from what;
    it is printed on the brief.  Fewer than five inputs, or a reference that
    answers the same on all of them, makes the check vacuous."""
    tol = float(spec.get("tolerance", 0))
    inputs = [str(i) for i in spec["inputs"]]
    outs, bad = [], []
    for i in inputs:
        got = []
        for which in ("reference", "candidate"):
            r = sh(project, proc.substitute(spec[which], {"input": i}), spec.get("cwd"), int(spec.get("timeout", 600)),
                   shell=spec.get("shell"), spec=spec)
            if r.returncode != 0 or not r.stdout.strip():
                raise CribrateError(f"{which} failed on input {i}: {tail(r, 2)}")
            got.append(r.stdout.strip().splitlines()[-1].strip())
        outs.append(got[0])
        if not close(got[0], got[1], tol):
            bad.append(f"input {i}: reference {got[0]}, candidate {got[1]}")
    if bad:
        return dict(status="fail", summary=f"{len(bad)} of {len(inputs)} inputs disagree; first: {bad[0]}",
                    details="\n".join(bad))
    if len(inputs) < 5 or len(set(outs)) < 2:
        return dict(status="vacuous", summary="needs at least five inputs on which the reference gives different answers")
    return dict(status="pass", summary=f"agree on {len(inputs)} inputs ({len(set(outs))} distinct answers)",
                notes=[f"Independence of the reference, as declared: {spec.get('independent', 'not stated')}"])

differential.inputs = lambda spec: list(spec.get("files") or [])


# -------------------------------- reading --------------------------------

def reading(project, claim, spec):
    """The part that only a person can do, made explicit and small.
    establishes: the obligation; files: what to read (path, or {path,
    lines: [a, b]}); question: what to decide while reading.  The check is
    one question; answering it records that a named person read exactly
    this content."""
    items, n, basis, look = [], 0, [], []
    for t in specs(spec["files"]):
        text = read(project.root / t["path"]).split("\n")
        a, b = t.get("lines") or (1, len(text))
        part = text[a - 1:b]
        n += len([l for l in part if l.strip()])
        basis.append(sha("\n".join(part)))
        items.append(f"{t['path']} lines {a}-{b}")
        look.append([t["path"], a])
    minutes = spec.get("minutes") or max(3, round(n / 6))
    q = spec.get("question") or {
        "statement": "Does the formal statement, with these definitions, say what the claim says? "
                     "Check types, domains, quantifier order and every hypothesis.",
        "derivation": "Does each step follow from the steps and results it cites?",
        "fidelity": "Does this code compute what the claim describes?",
        "sources": "Does each source say what is attributed to it?",
        "analysis": "Does the verdict follow from the data under the registered rule?",
    }[spec["establishes"]]
    return dict(status="ask", summary=f"{n} lines to be read by a person (about {minutes} min)",
                questions=[question("|".join(basis), q, "Read: " + "; ".join(items), minutes,
                                    answers=("it does", "it does not"), look=look)])

reading.inputs = lambda spec: [t["path"] for t in specs(spec["files"])]
