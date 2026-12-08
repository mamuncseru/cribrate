"""An index of every number in a set of artifact files.

`scan` (design section 7.3) looks each report number up among the numeric
leaves of the artifacts under ``--against``.  This module walks those
directories and builds that index once; lookups are then a binary search
on the sorted values, so a few hundred report numbers against thousands of
files take seconds.

What is read, and the key each leaf gets:

- **JSON** (``.json``): every number, with its text exactly as written
  (``0.9130`` stays ``0.9130``).  Key: an RFC 6901 JSON Pointer, ``/test/acc``.
  Strings, booleans, ``NaN`` and ``Infinity`` are not numbers here.
- **JSON Lines** (``.jsonl``, ``.ndjson``): the same per line.  Key:
  ``line <n> <pointer>``, lines counted from 1, e.g. ``line 3 /acc``.
- **CSV and TSV** (``.csv``, ``.tsv``): every cell that is a plain number
  (a trailing ``%`` is allowed and dropped).  The first row is the header.
  Key: ``column=<name>&row=<first column>:<value>`` when the first column
  looks like an id (non-empty, unique values, and either not all numbers or
  a header such as ``id``, ``run``, ``seed``, ``model``); otherwise
  ``column=<name>&row-index=<n>`` with data rows counted from 0.  ``%``,
  ``&``, ``=`` and ``:`` in names are written ``%25``, ``%26``, ``%3D``,
  ``%3A``.  A blank or repeated header is ``column-index=<i>``.
- **Notebooks** (``.ipynb``): outputs only.  Key:
  ``cell-id=<id>/output/<n>/<mime>`` followed by a JSON Pointer for
  ``application/json`` or ``#<k>`` (the k-th number, from 0) for
  ``text/plain`` and stream text.  Cells without an id (nbformat before 4.5)
  use ``cell-index=<i>`` instead.

Numbers under counter and id keys (``iter``, ``step``, ``seed``, ``run``,
``id``, ..., and ``epoch`` in logs; see `COUNTER_KEYS`) are left out and
only counted: they hold every whole number and would be a source for
anything.

Directories are walked in a fixed order on every platform: names compared
after Unicode NFC normalisation, by code point, case-sensitively.  Paths are
stored ``/``-separated.  Nothing is skipped silently: hidden and tool
directories, links to directories, files in formats scan does not read,
binary files, files over the size limit and files that do not parse are
each recorded as a `Skip` with a reason, and counted in the output.

Exclude patterns (``--exclude GLOB``) are matched, case-sensitively on
every platform, against the ``/``-separated path of each file and
directory relative to the ``--against`` path it was found under (for an
``--against`` file, its name).  ``*`` and ``?`` stay within one path part,
``**`` spans any number of parts (``**/fplll-strategies``), and ``[...]``
is a character class.  An excluded directory excludes everything in it.
Excluded files are recorded as skipped, one by one, and a pattern that
matched nothing is noted.

Each file also records its modification time and its run: the directory it
is in.  Files that are versions of each other (``runs/cutmix-s2-old/`` and
``runs/cutmix-s2/``, or ``metrics.json`` and ``metrics_old.json``) share a
`version_group`: the same run family (the directory holding the run
directories), the same run name and the same file name once markers of
older copies and dated reruns are removed (`version_stem`).  `scan` uses
it to find stale numbers.
"""

from __future__ import annotations

import bisect
import csv
import io
import json
import os
import re
import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from .literals import parse_decimal, plain_numbers

MAX_BYTES = 64 * 1024 * 1024
FORMATS = {".json": "json", ".jsonl": "jsonl", ".ndjson": "jsonl", ".csv": "csv", ".tsv": "tsv", ".ipynb": "ipynb"}
SKIP_DIRS = {"__pycache__", "node_modules", "site-packages"}
ID_HEADERS = {"id", "name", "run", "run_id", "model", "method", "seed", "epoch", "step", "split", "dataset", "task",
              "config", "variant", "experiment", "setting", "fold", "key", "label", "metric", "system", "baseline"}
# Keys that count or name things rather than measure them.  Their numbers
# are not indexed: a log's iteration counter holds every whole number, and
# would be a source for any "25%" or "3" in a report.  Epochs are counters
# only in logs (JSONL, CSV, TSV); a JSON summary's "epoch" may be a result.
COUNTER_KEYS = {"iter", "iters", "iteration", "step", "global_step", "seed", "run", "run_id", "id", "idx",
                "index", "trial", "fold", "line", "row"}
LOG_COUNTER_KEYS = {"epoch"}


def key_name(key: str) -> str:
    """The last name in a leaf key: ``acc`` for ``/test/acc`` or
    ``line 3 /acc``, ``loss`` for ``column=loss&row-index=0``."""
    if key.startswith("column="):
        name = key[len("column="):].partition("&")[0]
        return name.replace("%3A", ":").replace("%3D", "=").replace("%26", "&").replace("%25", "%")
    last = key.rpartition("/")[2]
    return last.replace("~1", "/").replace("~0", "~")


@dataclass(frozen=True)
class Leaf:
    """One number in one artifact: where it is and its text as written."""

    file: str
    key: str
    text: str
    value: Decimal


@dataclass(frozen=True)
class ArtifactFile:
    """One file that was read.  `run` is its directory; `version_group`
    is shared by files that look like versions of the same output."""

    path: str
    format: str
    mtime_ns: int
    run: str
    version_group: tuple
    leaves: int
    marked_old: bool = False

    @property
    def age(self) -> tuple:
        """Sort key from older to newer: a name marked old comes first, then
        the modification time."""
        return (0 if self.marked_old else 1, self.mtime_ns)


@dataclass(frozen=True)
class Skip:
    """A file or directory that was not read, and why."""

    path: str
    reason: str


class ArtifactError(ValueError):
    """An --against path does not exist, or an --exclude pattern is not valid."""


EXCLUDED = "excluded by --exclude"


def glob_regex(pattern: str) -> re.Pattern:
    """The regular expression for one exclude pattern (see the module text).
    Raises ArtifactError for an empty pattern or an unclosed ``[``."""
    pat = pattern.replace("\\", "/").strip("/")
    while pat.startswith("./"):
        pat = pat[2:]
    if not pat:
        raise ArtifactError(f"--exclude {pattern!r} is empty; give a glob such as '**/fplll-strategies'")
    out, i = [], 0
    while i < len(pat):
        c = pat[i]
        if pat.startswith("**", i):
            j = i + 2
            at_start = i == 0 or pat[i - 1] == "/"
            if at_start and (j == len(pat) or pat[j] == "/"):
                if j == len(pat):
                    out.append(".*")
                    i = j
                else:
                    out.append("(?:.*/)?")
                    i = j + 1
                continue
            out.append("[^/]*")
            i = j
        elif c == "*":
            out.append("[^/]*")
            i += 1
        elif c == "?":
            out.append("[^/]")
            i += 1
        elif c == "[":
            j = pat.find("]", i + 2 if pat[i + 1:i + 2] in ("!", "^", "]") else i + 1)
            if j < 0:
                raise ArtifactError(f"--exclude {pattern!r} has an unclosed '['")
            body = pat[i + 1:j]
            if body[:1] in ("!", "^"):
                body = "^" + body[1:]
            out.append("(?!/)[" + body.replace("\\", "\\\\") + "]")
            i = j + 1
        else:
            out.append(re.escape(c))
            i += 1
    return re.compile("".join(out))


class _Excluder:
    """The exclude patterns, and which of them matched anything."""

    def __init__(self, patterns):
        self.patterns = [(p, glob_regex(p)) for p in patterns]
        self.used: set[str] = set()

    def __bool__(self) -> bool:
        return bool(self.patterns)

    def match(self, rel: str) -> bool:
        hit = False
        for p, rx in self.patterns:
            if rx.fullmatch(rel):
                self.used.add(p)
                hit = True
        return hit

    def unused(self) -> list[str]:
        return [p for p, _ in self.patterns if p not in self.used]


# --- file names and versions -------------------------------------------------

_MARK = (r"(?:old|prev|previous|bak|backup|orig|original|stale|outdated|copy|v\d+|rev\d+|try\d+|attempt\d+|"
         r"rerun\d*|retry\d*|\d{8}(?:[T_\-]?\d{4,6})?|\d{4}-\d{2}-\d{2}(?:[T_\-]\d{2}[\-:.]?\d{2}(?:[\-:.]?\d{2})?)?)")
_TRAILING_MARKS = re.compile(rf"(?i)(?:[\-_. ]{_MARK})+$")
_LEADING_MARKS = re.compile(rf"(?i)^(?:{_MARK}[\-_. ])+")
_WHOLE_MARK = re.compile(rf"(?i)^{_MARK}$")
_OLD_WORD = re.compile(r"(?i)(?:^|[\-_. ])(?:old|prev|previous|bak|backup|stale|outdated|orig|original)(?:$|[\-_. ])")


def version_stem(name: str) -> str:
    """`name` without the markers people add to older copies or dated
    reruns: ``cutmix-s2-old`` -> ``cutmix-s2``, ``2026-12-07_mixup`` ->
    ``mixup``, ``metrics_v2`` -> ``metrics``.  Seeds and other numbers that
    tell runs apart (``mixup-s1``) are kept.  Marks are removed until none
    is left, so ``v1-old`` and ``v1`` both have the empty stem."""
    while True:
        if _WHOLE_MARK.match(name):
            return ""
        stripped = _LEADING_MARKS.sub("", _TRAILING_MARKS.sub("", name))
        if stripped == name:
            return name
        name = stripped


def _nfc(name: str) -> str:
    return unicodedata.normalize("NFC", name)


def _posix(path: str | Path) -> str:
    text = str(path).replace(os.sep, "/") if os.sep != "/" else str(path)
    while text.startswith("./"):
        text = text[2:]
    return _nfc(text.rstrip("/") or ".")


def _marked_old(display: str) -> bool:
    """True when the file's name or its directory's name says it is an
    older copy (old, prev, bak, backup, stale, outdated, orig)."""
    parts = display.split("/")
    names = [parts[-1].rpartition(".")[0] or parts[-1]] + ([parts[-2]] if len(parts) > 1 else [])
    return any(_OLD_WORD.search(n) for n in names)


def _version_group(display: str) -> tuple:
    parts = display.split("/")
    name = parts[-1]
    stem, dot, ext = name.rpartition(".")
    if not dot:
        stem, ext = name, ""
    run = parts[-2] if len(parts) > 1 else ""
    family = "/".join(parts[:-2])
    return (family, version_stem(run), version_stem(stem), ext)


# --- readers ---------------------------------------------------------------

class _Num(str):
    """A JSON number kept as its text."""


def _bad_constant(name):
    return None


def _pointer(parts) -> str:
    return "".join("/" + str(p).replace("~", "~0").replace("/", "~1") for p in parts)


def _json_leaves(obj, prefix: str = ""):
    """(pointer, text) for every number in a parsed JSON value, in document order."""
    stack = [(prefix, obj)]
    while stack:
        ptr, node = stack.pop()
        if isinstance(node, _Num):
            yield ptr, str(node)
        elif isinstance(node, dict):
            stack.extend((ptr + _pointer([k]), v) for k, v in reversed(list(node.items())))
        elif isinstance(node, list):
            stack.extend((f"{ptr}/{i}", v) for i, v in reversed(list(enumerate(node))))


def _loads(text: str):
    return json.loads(text, parse_float=_Num, parse_int=_Num, parse_constant=_bad_constant)


def _read_json(text: str):
    return list(_json_leaves(_loads(text))), []


def _read_jsonl(text: str):
    out, bad = [], []
    for n, line in enumerate(text.split("\n"), 1):
        if not line.strip():
            continue
        try:
            obj = _loads(line)
        except ValueError:
            bad.append(n)
            continue
        out += [(f"line {n} {ptr}", t) for ptr, t in _json_leaves(obj)]
    return out, ([f"{len(bad)} line(s) are not JSON (first: line {bad[0]}); the other lines were read"] if bad else [])


def _q(text: str) -> str:
    return text.replace("%", "%25").replace("&", "%26").replace("=", "%3D").replace(":", "%3A")


def _read_table(text: str, delimiter: str):
    rows = list(csv.reader(io.StringIO(text, newline=""), delimiter=delimiter))
    rows = [r for r in rows if any(c.strip() for c in r)]
    if not rows:
        return [], []
    header = [h.strip() for h in rows[0]]
    body = rows[1:]
    seen: dict[str, int] = {}
    for h in header:
        seen[h] = seen.get(h, 0) + 1
    names = [f"column={_q(h)}" if h and seen[h] == 1 else f"column-index={i}" for i, h in enumerate(header)]
    first = [r[0].strip() if r else "" for r in body]
    id_column = bool(body) and len(header) > 1 and all(first) and len(set(first)) == len(first) and (
        header[0].lower() in ID_HEADERS or any(parse_decimal(v) is None for v in first))
    out = []
    for n, row in enumerate(body):
        where = f"row={_q(header[0])}:{_q(first[n])}" if id_column else f"row-index={n}"
        for i, cell in enumerate(row):
            if id_column and i == 0:
                continue
            d = parse_decimal(cell)
            if d is None:
                continue
            col = names[i] if i < len(names) else f"column-index={i}"
            out.append((f"{col}&{where}", cell.strip().rstrip("%").rstrip()))
    return out, []


def _text(value) -> str:
    return "".join(value) if isinstance(value, list) else str(value)


def _read_ipynb(text: str):
    nb = _loads(text)
    out, notes = [], []
    cells = nb.get("cells", []) if isinstance(nb, dict) else []
    no_id = 0
    for ci, cell in enumerate(cells):
        if not isinstance(cell, dict):
            continue
        cid = cell.get("id")
        if isinstance(cid, str) and cid:
            base = f"cell-id={cid}"
        else:
            base, no_id = f"cell-index={ci}", no_id + 1
        for oi, output in enumerate(cell.get("outputs") or []):
            if not isinstance(output, dict):
                continue
            if output.get("output_type") == "stream":
                for k, t in enumerate(plain_numbers(_text(output.get("text", "")))):
                    out.append((f"{base}/output/{oi}/stream#{k}", t))
                continue
            data = output.get("data") or {}
            if isinstance(data.get("application/json"), (dict, list)):
                out += [(f"{base}/output/{oi}/application/json{ptr}", t)
                        for ptr, t in _json_leaves(data["application/json"])]
            if "text/plain" in data:
                for k, t in enumerate(plain_numbers(_text(data["text/plain"]))):
                    out.append((f"{base}/output/{oi}/text/plain#{k}", t))
    if no_id:
        notes.append(f"{no_id} cell(s) have no id (nbformat before 4.5); their keys use the cell index")
    return out, notes


READERS = {"json": _read_json, "jsonl": _read_jsonl, "csv": lambda t: _read_table(t, ","),
           "tsv": lambda t: _read_table(t, "\t"), "ipynb": _read_ipynb}


# --- the index -------------------------------------------------------------

@dataclass
class ArtifactIndex:
    """Every numeric leaf under the --against paths, sorted by value."""

    files: list[ArtifactFile] = field(default_factory=list)
    leaves: list[Leaf] = field(default_factory=list)
    skipped: list[Skip] = field(default_factory=list)
    notes: list[Skip] = field(default_factory=list)
    counters: int = 0  # numbers left out because their key is a counter or an id (see COUNTER_KEYS)

    def __post_init__(self):
        self._finish()

    def _finish(self) -> None:
        self.leaves.sort(key=lambda l: (l.value, l.file, l.key))
        self._values = [l.value for l in self.leaves]
        self._at = {(l.file, l.key): l for l in self.leaves}
        self._file = {f.path: f for f in self.files}
        groups: dict[tuple, list[ArtifactFile]] = {}
        for f in self.files:
            groups.setdefault(f.version_group, []).append(f)
        self._versions = {k: sorted(v, key=lambda f: (f.age, f.path)) for k, v in groups.items() if len(v) > 1}

    @classmethod
    def build(cls, against, *, root: str | Path | None = None, max_bytes: int = MAX_BYTES,
              exclude=()) -> "ArtifactIndex":
        """Index every artifact under each path in `against` (directories or
        single files), leaving out paths that match an `exclude` glob.
        Paths are shown relative to `root` when given and the file is under
        it, otherwise as the --against path given joined with the path
        below it.  Raises ArtifactError for a missing path or a bad glob."""
        index = cls()
        excluder = _Excluder([exclude] if isinstance(exclude, str) else list(exclude))
        seen: set[str] = set()
        base = Path(root) if root is not None else None
        for given in against:
            p = Path(given)
            if base is not None and not p.is_absolute():
                p = base / p
            if not p.exists():
                raise ArtifactError(f"{_posix(given)} does not exist")
            label = _posix(given)
            if base is not None:
                try:
                    label = _posix(p.resolve().relative_to(base.resolve()))
                except ValueError:
                    pass
            for path, display in _walk(p, label, index.skipped, excluder):
                real = os.path.normcase(str(path.resolve()))
                if real in seen:
                    continue
                seen.add(real)
                index._read(path, display, max_bytes)
        for pattern in excluder.unused():
            index.notes.append(Skip(f"--exclude {pattern}", "matched no path"))
        index._finish()
        return index

    def _read(self, path: Path, display: str, max_bytes: int) -> None:
        fmt = FORMATS.get(path.suffix.lower())
        if fmt is None:
            self.skipped.append(Skip(display, "not a format scan reads"))
            return
        try:
            st = path.stat()
            if st.st_size > max_bytes:
                self.skipped.append(Skip(display, f"larger than {max_bytes // (1024 * 1024)} MB"))
                return
            data = path.read_bytes()
        except OSError as e:
            self.skipped.append(Skip(display, f"could not be read ({e.strerror or e})"))
            return
        if b"\0" in data[:8192]:
            self.skipped.append(Skip(display, "binary, not text"))
            return
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            self.skipped.append(Skip(display, "not UTF-8 text"))
            return
        try:
            found, notes = READERS[fmt](text)
        except (ValueError, csv.Error, RecursionError) as e:
            self.skipped.append(Skip(display, f"could not be parsed as {fmt.upper()} ({str(e).splitlines()[0][:80]})"))
            return
        self.notes += [Skip(display, n) for n in notes]
        count = 0
        counters = COUNTER_KEYS | (LOG_COUNTER_KEYS if fmt in ("jsonl", "csv", "tsv") else set())
        for key, text_value in found:
            value = parse_decimal(text_value)
            if value is None:
                continue
            if key_name(key).lower() in counters:
                self.counters += 1
                continue
            self.leaves.append(Leaf(display, key, text_value, value))
            count += 1
        run = display.rpartition("/")[0]
        self.files.append(ArtifactFile(display, fmt, st.st_mtime_ns, run, _version_group(display), count,
                                       _marked_old(display)))

    # Lookups.

    def between(self, lo: Decimal, hi: Decimal) -> list[Leaf]:
        """Leaves with lo <= value <= hi, by value, then file, then key."""
        return self.leaves[bisect.bisect_left(self._values, lo):bisect.bisect_right(self._values, hi)]

    def count_between(self, lo: Decimal, hi: Decimal) -> int:
        """How many leaves have lo <= value <= hi."""
        return bisect.bisect_right(self._values, hi) - bisect.bisect_left(self._values, lo)

    def neighbours(self, value: Decimal, k: int = 2) -> list[Leaf]:
        """Up to `k` leaves on each side of `value` in sorted order."""
        i = bisect.bisect_left(self._values, value)
        return self.leaves[max(0, i - k):i + k]

    def at(self, file: str, key: str) -> Leaf | None:
        """The leaf at `key` in `file`, if there is one."""
        return self._at.get((file, key))

    def file(self, path: str) -> ArtifactFile | None:
        """What was recorded for one indexed file."""
        return self._file.get(path)

    def newer_versions(self, path: str) -> list[ArtifactFile]:
        """Files in the same version group as `path` that are newer, newest
        first.  A name marked old (``-old``, ``_bak``, ...) is older than one
        that is not, whatever the file times say (a fresh checkout resets
        them); otherwise the later modification time is newer, and equal
        times make neither newer."""
        f = self._file.get(path)
        if f is None or f.version_group not in self._versions:
            return []
        return [g for g in reversed(self._versions[f.version_group]) if g.age > f.age]

    def skip_summary(self) -> dict[str, int]:
        """Number of skipped paths per reason, reasons sorted."""
        counts: dict[str, int] = {}
        for s in self.skipped:
            reason = "could not be parsed" if s.reason.startswith("could not be parsed") else s.reason
            counts[reason] = counts.get(reason, 0) + 1
        return dict(sorted(counts.items()))


def _excluded_files(top: Path, shown: str, skipped: list[Skip]) -> None:
    """Record every file under an excluded directory as skipped, so that
    the count is the number of files left out."""
    stack = [(top, shown)]
    while stack:
        here, at = stack.pop()
        try:
            entries = sorted(os.scandir(here), key=lambda e: _nfc(e.name))
        except OSError as e:
            skipped.append(Skip(at, f"could not be read ({e.strerror or e})"))
            continue
        subdirs = []
        for e in entries:
            display = f"{at}/{_nfc(e.name)}"
            try:
                if e.is_dir(follow_symlinks=False):
                    subdirs.append((Path(e.path), display))
                    continue
            except OSError:
                pass
            skipped.append(Skip(display, EXCLUDED))
        stack.extend(reversed(subdirs))


def _walk(top: Path, label: str, skipped: list[Skip], excluder: _Excluder | None = None):
    """(path, display path) for every file under `top`, in NFC code-point
    order; skipped and excluded paths are added to `skipped`."""
    if top.is_file():
        if excluder and excluder.match(_nfc(top.name)):
            skipped.append(Skip(label, EXCLUDED))
            return
        yield top, label
        return
    stack = [(top, label, "")]
    while stack:
        here, shown, rel_here = stack.pop()
        try:
            entries = sorted(os.scandir(here), key=lambda e: _nfc(e.name))
        except OSError as e:
            skipped.append(Skip(shown, f"could not be read ({e.strerror or e})"))
            continue
        subdirs = []
        for e in entries:
            name = _nfc(e.name)
            display = name if shown == "." else f"{shown}/{name}"
            rel = f"{rel_here}/{name}" if rel_here else name
            if excluder and excluder.match(rel):
                try:
                    is_tree = e.is_dir(follow_symlinks=False)
                except OSError:
                    is_tree = False
                if is_tree:
                    _excluded_files(Path(e.path), display, skipped)
                else:
                    skipped.append(Skip(display, EXCLUDED))
                continue
            try:
                is_dir = e.is_dir(follow_symlinks=False)
                if e.is_symlink() and Path(e.path).is_dir():
                    skipped.append(Skip(display, "a link to a directory, not followed"))
                    continue
            except OSError:
                is_dir = False
            if is_dir:
                if name.startswith(".") or name in SKIP_DIRS:
                    skipped.append(Skip(display, "hidden or tool directory"))
                else:
                    subdirs.append((Path(e.path), display, rel))
            elif e.is_file():
                yield Path(e.path), display
        stack.extend(reversed(subdirs))
