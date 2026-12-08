"""Cold-start scan: which numbers in a report have a source in the artifacts.

`scan_report` reads a Markdown or LaTeX report, finds its numbers (`literals`),
indexes every number in the artifact files under the ``--against`` paths
(`artifacts`), and gives each result-like number one status.  Nothing is
written to disk.  These are leads, not verdicts: a match found by searching
shows only that the value exists somewhere (design sections 2.1, 7.2, 7.3).

Matching (design 7.2).  The report literal's own precision decides.  An
artifact value is a candidate when rounding it, times a scale of 1 or 100
(fraction or percent), at the literal's last digit gives the literal.
Scale 100 is used only for values that can be fractions: at most 1 in
size, written with a decimal point or exponent, and not under a p-value
key (``p``, ``p_value``, ``q``, ...).
Rounding is half up; a value that matches only when halves round to even
is still a candidate, with a precision note.  ``±`` values and range
endpoints are separate numbers and are matched one by one.

Statuses:

- **MATCH**: exactly one candidate (file and key).
- **AMBIGUOUS**: candidates at several files or keys; the decoy rule.  The
  report must say which run, split or key it means.
- **STALE**: the only candidates are in files that have a newer version
  (same run family, see `artifacts.version_stem`) holding a different value
  at the same key.
- **NEAR**: no candidate, but an artifact value within 5% relative (shown).
- **NO_SOURCE**: none of the above.
- **CONTEXT**: not result-like (a year, a reference, a count, ...); not
  checked unless ``all_numbers`` is set.

The coincidence test.  A short number like ``0.9`` or ``3`` will round
from many unrelated artifact values, so finding several of them says
little.  Scan counts the artifact values within ten rounding steps either
side of the literal, at both scales: 21 bins of the literal's width.  When
at least `COINCIDENCE_COUNT` (15) values fall in that window, the expected
number of chance values in the literal's own bin is at least 15/21 (about
0.71, just above ln 2), so under a Poisson model a chance match is more
likely than not.  Then several candidates are reported as MATCH with a
precision warning instead of AMBIGUOUS, and a single candidate carries the
same warning.  A warned MATCH is always listed in the text output, with its
sentence, and `ScanNumber.warnings` names the warnings in the JSON:
``chance`` (the coincidence test), ``half-even`` (matches only when halves
round to even), ``derived`` (a difference of two values) and ``bound`` (an
inequality, below).

Bounds.  A literal written as a bound (``p < 0.001``, ``at least 90%``) is
never matched by rounding.  Artifact values that satisfy it within a factor
of ten (0.0001 to 0.001 for ``< 0.001``) are its candidates: one is a MATCH,
several are AMBIGUOUS.  A value that rounds to the bound but breaks it
(0.0014 for ``p < 0.001``) is named in the note, and without a satisfying
value the number is NO_SOURCE.

Derived numbers.  For a number next to a comparison word ("improves",
"gain", "over", "vs", "higher than", "points", ...) that has no direct
candidate, scan tries differences of two values: the same column of one
table, the same final key of one JSON file, or the same key in files of the
same name under sibling run directories, the last only between values that
other numbers of the report match directly (design 7.3: "differences of two
matched means", not seed-by-seed differences).  A derived candidate is
MATCH only when it is the one difference that rounds to the literal and the
coincidence test finds no crowd; otherwise it is AMBIGUOUS.  A signed
literal (``-2.31``, ``+2.31``) is matched only when the sentence names the
two sides (a table row, JSON key or run name) in the order that gives its
sign; the wrong order is NO_SOURCE, and sides it cannot find make it
AMBIGUOUS.  The search is bounded: a group of more than `MAX_GROUP` (40)
values is not paired, and at most `MAX_DIFFERENCES` (1,000,000) differences
are formed; groups left out are counted, for each reason, in
`ScanResult.derived_too_large` and `ScanResult.derived_over_budget`.  A
difference that matches is only ever a candidate, never better than a
direct match.
"""

from __future__ import annotations

import bisect
import itertools
import os
import re
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Context, Decimal, InvalidOperation, localcontext
from pathlib import Path

from .artifacts import ArtifactError, ArtifactIndex, Leaf, key_name
from .literals import Number, ReportFormatError, extract_file

STATUSES = ("MATCH", "AMBIGUOUS", "STALE", "NEAR", "NO_SOURCE", "CONTEXT")
FLAGGED = ("AMBIGUOUS", "STALE", "NEAR", "NO_SOURCE")
SCALES = (1, 100)
NEAR_LIMIT = Decimal("0.05")
COINCIDENCE_STEPS = 10
COINCIDENCE_COUNT = 15
MAX_GROUP = 40
MAX_DIFFERENCES = 1_000_000
MAX_LISTED = 20
MAX_DIGITS = 4000  # longer numbers are never matched (no unbounded arithmetic on untrusted input)
NUMBER_SHOWN = 14  # widest number shown in the plain output's tables

_CTX = Context(prec=60)
_EXACT = Context(prec=2 * MAX_DIGITS)


class ScanError(Exception):
    """The scan cannot run: a missing path or a report it cannot read."""


@dataclass(frozen=True)
class Candidate:
    """An artifact value that rounds to the report literal at `scale`.
    For a derived candidate, `derived` holds the two leaves in the order
    they are subtracted, and `sign` says whether the literal's own sign was
    checked: "unsigned" (the literal has none), "ok", "flipped" (the
    sentence names the two sides the other way round) or "unknown"."""

    file: str
    key: str
    value: str
    scale: int
    half_even_only: bool = False
    derived: tuple = ()
    sign: str = ""

    def to_dict(self) -> dict:
        """The contract shape: file, key, value (decimal text), scale."""
        return {"file": self.file, "key": self.key, "value": self.value, "scale": self.scale}

    def where(self) -> str:
        """File and key, as shown to people."""
        return f"{self.file} {self.key}" + (" (x100)" if self.scale == 100 else "")


@dataclass(frozen=True)
class Near:
    """The closest artifact value when nothing rounds to the literal."""

    file: str
    key: str
    value: str
    relative_error: Decimal

    def to_dict(self) -> dict:
        """The contract shape; relative_error as decimal text, 2 significant digits."""
        return {"file": self.file, "key": self.key, "value": self.value,
                "relative_error": _significant(self.relative_error, 2)}


@dataclass(frozen=True)
class ScanNumber:
    """One report number and what scan found for it.  `warnings` qualify a
    MATCH or AMBIGUOUS (see WARNINGS); they are in the JSON so that agents
    need not read the note."""

    number: Number
    status: str
    candidates: tuple = ()
    total_candidates: int = 0
    near: Near | None = None
    note: str = ""
    warnings: tuple = ()

    def to_dict(self) -> dict:
        """The contract shape for one number."""
        n = self.number
        return {"text": n.text, "line": n.line, "col": n.col, "context": n.context, "status": self.status,
                "candidates": [c.to_dict() for c in self.candidates],
                "near": self.near.to_dict() if self.near else None, "note": self.note,
                "warnings": list(self.warnings)}

    @property
    def precision_warning(self) -> bool:
        """A match that may be a coincidence or depends on the rounding mode."""
        return bool(set(self.warnings) & {"chance", "half-even"})


@dataclass
class ScanResult:
    """The outcome of one scan.  `index` is kept for summaries (files read,
    files skipped); `to_dict` is the stable JSON contract."""

    report: str
    against: list[str]
    numbers: list[ScanNumber]
    index: ArtifactIndex
    derived_too_large: int = 0
    derived_over_budget: int = 0
    exclude: tuple = ()

    @property
    def derived_skipped(self) -> int:
        """Groups not searched for differences, for either reason."""
        return self.derived_too_large + self.derived_over_budget

    @property
    def counts(self) -> dict[str, int]:
        """How many numbers have each status; every status is present."""
        counts = dict.fromkeys(STATUSES, 0)
        for n in self.numbers:
            counts[n.status] += 1
        return counts

    @property
    def flagged(self) -> list[ScanNumber]:
        """Numbers that need someone: AMBIGUOUS, STALE, NEAR or NO_SOURCE."""
        return [n for n in self.numbers if n.status in FLAGGED]

    @property
    def exit_code(self) -> int:
        """0 when every checked number is MATCH, otherwise 1."""
        return 1 if self.flagged else 0

    def to_dict(self) -> dict:
        """The JSON contract shared with the MCP server and agents.
        `skipped` counts the artifact paths not read, by reason (excluded
        ones among them), so that nothing is left out silently."""
        return {"report": self.report, "against": list(self.against), "counts": self.counts,
                "skipped": {"total": len(self.index.skipped), "reasons": self.index.skip_summary()},
                "numbers": [n.to_dict() for n in self.numbers]}


# --- rounding --------------------------------------------------------------

def _quantum(exponent: int) -> Decimal:
    return Decimal((0, (1,), exponent))


def _rounds_to(value: Decimal, scale: int, literal: Decimal, exponent: int, rounding: str) -> bool:
    """True when value x scale, rounded at 10**exponent, equals literal.
    Exact for any number of digits up to MAX_DIGITS; longer is no match."""
    digits = max(value.adjusted() + 3, literal.adjusted() + 1) - exponent + 2
    if digits > MAX_DIGITS:
        return False
    with localcontext(Context(prec=max(60, digits))):
        try:
            return (value * scale).quantize(_quantum(exponent), rounding=rounding) == literal
        except InvalidOperation:  # pragma: no cover - the precision above is always enough
            return False


def _bounds(literal: Decimal, exponent: int, scale: int, steps: int = 0) -> tuple[Decimal, Decimal]:
    """Artifact values that could round to `literal` (widened by `steps`
    rounding steps either side), at `scale`."""
    digits = max(literal.adjusted(), exponent + 2) - exponent + 8
    with localcontext(Context(prec=max(60, digits))):
        half = _quantum(exponent) * (Decimal(steps) + Decimal("0.5"))
        return (literal - half) / scale, (literal + half) / scale


def _significant(d: Decimal, digits: int) -> str:
    """`d` rounded half up to `digits` significant digits, in plain notation."""
    if d == 0:
        return "0"
    with localcontext(_CTX):
        q = d.quantize(_quantum(d.adjusted() - digits + 1), rounding=ROUND_HALF_UP)
    return format(q, "f")


_P_VALUE = re.compile(r"(?i)^(?:p|q)(?:[_\-. ]?(?:val(?:ue)?s?|adj(?:usted)?))?$|^fdr$")


def _fraction(leaf: Leaf) -> bool:
    """Whether an artifact value may be a fraction shown as a percentage
    (scale 100): at most 1 in size, not written as a whole number, and not
    a p-value or q-value."""
    return (abs(leaf.value) <= 1 and any(c in leaf.text for c in ".eE")
            and not _P_VALUE.match(key_name(leaf.key)))


# --- derived values ----------------------------------------------------------

@dataclass(frozen=True)
class _Difference:
    value: Decimal
    high: Leaf
    low: Leaf


class _Differences:
    """Sorted differences of pairs of comparable values (see module text).
    `matched` holds the (file, key) of values that other report numbers
    match; only those are paired across run directories."""

    def __init__(self, index: ArtifactIndex, matched: frozenset = frozenset()):
        groups: dict[tuple, list[Leaf]] = {}
        for leaf in index.leaves:
            f = index.file(leaf.file)
            if f is None:  # pragma: no cover - every leaf comes from an indexed file
                continue
            if leaf.key.startswith(("column=", "column-index=")):
                groups.setdefault(("table", leaf.file, leaf.key.partition("&")[0]), []).append(leaf)
                continue
            if f.format == "json":
                depth = leaf.key.count("/")
                last = leaf.key.rpartition("/")[2]
                groups.setdefault(("keys", leaf.file, depth, last), []).append(leaf)
            if (leaf.file, leaf.key) in matched:
                parts = f.path.split("/")
                groups.setdefault(("runs", "/".join(parts[:-2]), parts[-1], leaf.key), []).append(leaf)
        self.too_large = 0
        self.over_budget = 0
        diffs: list[_Difference] = []
        for key in sorted(groups, key=repr):
            members = groups[key]
            if len(members) < 2:
                continue
            if len(members) > MAX_GROUP:
                self.too_large += 1
                continue
            if len(diffs) + len(members) * (len(members) - 1) // 2 > MAX_DIFFERENCES:
                self.over_budget += 1
                continue
            members = sorted(members, key=lambda l: (l.file, l.key))
            for a, b in itertools.combinations(members, 2):
                if a.value == b.value:
                    continue
                high, low = (a, b) if a.value > b.value else (b, a)
                with localcontext(_EXACT):  # differences of indexed values are exact
                    diffs.append(_Difference(high.value - low.value, high, low))
        diffs.sort(key=lambda d: (d.value, d.high.file, d.high.key, d.low.file, d.low.key))
        self.diffs = diffs
        self._values = [d.value for d in diffs]

    def between(self, lo: Decimal, hi: Decimal) -> list[_Difference]:
        return self.diffs[bisect.bisect_left(self._values, lo):bisect.bisect_right(self._values, hi)]

    def count_between(self, lo: Decimal, hi: Decimal) -> int:
        return bisect.bisect_right(self._values, hi) - bisect.bisect_left(self._values, lo)


def _unquote(text: str) -> str:
    return text.replace("%3A", ":").replace("%3D", "=").replace("%26", "&").replace("%25", "%")


def _labels(a: Leaf, b: Leaf) -> tuple[str, str] | None:
    """What tells two compared values apart, as a report would name them:
    the row of a table, the first differing JSON key, or the first
    differing directory or file name."""
    if a.file == b.file:
        if a.key.startswith("column"):
            ra, rb = a.key.partition("&")[2], b.key.partition("&")[2]
            if not (ra.startswith("row=") and rb.startswith("row=")):
                return None
            return _unquote(ra.partition(":")[2]), _unquote(rb.partition(":")[2])
        pa, pb = a.key.split("/"), b.key.split("/")
    else:
        pa, pb = a.file.split("/"), b.file.split("/")
    for x, y in zip(pa, pb):
        if x != y:
            return x.replace("~1", "/").replace("~0", "~"), y.replace("~1", "/").replace("~0", "~")
    return None


def _mention(label: str, text: str) -> int:
    """Where `label` (or its longest word of three or more letters, so that
    run ``aug-s0`` is found in "augmentation") first appears in `text`;
    -1 when it does not."""
    label = label.lower()
    at = text.find(label)
    if at >= 0 or not label:
        return at
    words = sorted(re.findall(r"[^\W\d_]{3,}", label), key=len, reverse=True)
    return text.find(words[0]) if words else -1


def _orientation(n: Number, high: Leaf, low: Leaf) -> tuple[str, bool]:
    """For a signed literal: ("ok" | "flipped" | "unknown", whether the
    sentence names the lower value first)."""
    labels = _labels(high, low)
    if labels is None:
        return "unknown", False
    text = n.context.lower()
    at_high, at_low = _mention(labels[0], text), _mention(labels[1], text)
    if at_high < 0 or at_low < 0 or at_high == at_low:
        return "unknown", False
    low_first = at_low < at_high
    negative = n.value < 0
    return ("ok" if low_first == negative else "flipped"), low_first


# --- the scan --------------------------------------------------------------

_BOUND_WORDS = {"<": "below", "<=": "at most", ">": "above", ">=": "at least"}


def _holds(value: Decimal, relation: str, bound: Decimal) -> bool:
    return {"<": value < bound, "<=": value <= bound, ">": value > bound, ">=": value >= bound}[relation]


class _Scanner:
    """The matching rules of the module text, over one artifact index."""

    def __init__(self, index: ArtifactIndex):
        self.index = index
        self.matched: frozenset = frozenset()
        self._diffs: _Differences | None = None

    @property
    def diffs(self) -> _Differences:
        if self._diffs is None:
            self._diffs = _Differences(self.index, self.matched)
        return self._diffs

    def direct(self, n: Number) -> list[Candidate]:
        found: dict[tuple, Candidate] = {}
        for scale in SCALES:
            lo, hi = _bounds(n.value, n.exponent, scale)
            for leaf in self.index.between(lo, hi):
                if scale != 1 and not _fraction(leaf):
                    continue
                up = _rounds_to(leaf.value, scale, n.value, n.exponent, ROUND_HALF_UP)
                even = _rounds_to(leaf.value, scale, n.value, n.exponent, ROUND_HALF_EVEN)
                if (up or even) and (leaf.file, leaf.key) not in found:
                    found[(leaf.file, leaf.key)] = Candidate(leaf.file, leaf.key, leaf.text, scale, not up)
        return sorted(found.values(), key=lambda c: (c.file, c.key, c.scale))

    def derived(self, n: Number) -> list[Candidate]:
        literal = abs(n.value)
        signed = n.text[:1] in "+-"
        found: dict[tuple, Candidate] = {}
        for scale in SCALES:
            lo, hi = _bounds(literal, n.exponent, scale)
            for d in self.diffs.between(lo, hi):
                up = _rounds_to(d.value, scale, literal, n.exponent, ROUND_HALF_UP)
                even = _rounds_to(d.value, scale, literal, n.exponent, ROUND_HALF_EVEN)
                if not (up or even):
                    continue
                if scale != 1 and not (_fraction(d.high) and _fraction(d.low)):
                    continue
                sign, low_first = _orientation(n, d.high, d.low) if signed else ("unsigned", False)
                first, second = (d.low, d.high) if low_first else (d.high, d.low)
                value = -d.value if low_first else d.value
                file = first.file if first.file == second.file else f"{first.file} - {second.file}"
                key = first.key if first.key == second.key else f"{first.key} - {second.key}"
                if (file, key) not in found:
                    found[(file, key)] = Candidate(file, key, format(value, "f"), scale, not up, (first, second), sign)
        return sorted(found.values(), key=lambda c: (c.file, c.key, c.scale))

    def crowded(self, n: Number, derived: bool = False) -> int:
        """How many values lie within COINCIDENCE_STEPS rounding steps of the literal."""
        source = self.diffs if derived else self.index
        literal = abs(n.value) if derived else n.value
        return sum(source.count_between(*_bounds(literal, n.exponent, s, COINCIDENCE_STEPS)) for s in SCALES)

    def staleness(self, n: Number, c: Candidate):
        """None if `c` is current; "same" if a newer version of its file
        has the same value; else (newer file, newer leaf)."""
        for newer in self.index.newer_versions(c.file):
            leaf = self.index.at(newer.path, c.key)
            if leaf is None:
                continue
            same = any(_rounds_to(leaf.value, c.scale, n.value, n.exponent, rounding)
                       for rounding in (ROUND_HALF_UP, ROUND_HALF_EVEN))
            return "same" if same else (newer.path, leaf)
        return None

    def near(self, n: Number) -> Near | None:
        if n.value == 0:
            return None
        ranked = []
        with localcontext(_CTX):
            for scale in SCALES:
                for leaf in self.index.neighbours(n.value / scale):
                    if scale != 1 and not _fraction(leaf):
                        continue
                    rel = abs(leaf.value * scale - n.value) / abs(n.value)
                    ranked.append((rel, leaf.file, leaf.key, scale, leaf))
        if not ranked:
            return None
        rel, file, key, _, leaf = min(ranked, key=lambda r: r[:4])
        return Near(file, key, leaf.text, rel) if rel <= NEAR_LIMIT else None

    def check(self, n: Number) -> ScanNumber:
        """Direct matching only; `check_derived` tries differences later,
        once every number's direct candidates are known."""
        if n.relation:
            return self.bound(n)
        found = self.direct(n)
        fresh, stale = [], []
        for c in found:
            s = self.staleness(n, c)
            if s is None:
                fresh.append(c)
            elif s != "same":
                stale.append((c, s))
        if fresh:
            result = self.decide(n, fresh)
            if stale:
                result = _note(result, f"Older output also has it: {stale[0][0].where()}.")
            return result
        if stale:
            c, (newer, leaf) = stale[0]
            more = f" ({len(stale) - 1} more stale match(es))" if len(stale) > 1 else ""
            return ScanNumber(n, "STALE", tuple(c for c, _ in stale[:MAX_LISTED]), len(stale), None,
                              f"Matches only older output: {c.where()} has {c.value}; the newer {newer} has "
                              f"{leaf.text} there{more}.")
        return self.unsourced(n, tried=False)

    def unsourced(self, n: Number, tried: bool) -> ScanNumber:
        """NEAR or NO_SOURCE; `tried` when differences were searched too."""
        near = self.near(n)
        also = "; nor does a difference of two values" if tried else ""
        if near:
            pct = _significant(near.relative_error * 100, 2)
            return ScanNumber(n, "NEAR", (), 0, near,
                              f"No artifact value rounds to {n.text}{also}; nearest is {near.value} at "
                              f"{near.file} {near.key} ({pct}% off).")
        return ScanNumber(n, "NO_SOURCE", (), 0, None,
                          f"No artifact value rounds to {n.text}, as written or as a percentage{also}.")

    def check_derived(self, n: Number) -> ScanNumber:
        """For a number next to a comparison word with no direct source:
        differences of two values (see module text)."""
        cands = self.derived(n)
        if not cands:
            return self.unsourced(n, tried=True)
        good = [c for c in cands if c.sign in ("ok", "unsigned")]
        if good:
            return self.decide_derived(n, good)
        c = cands[0]
        first, second = c.derived
        shown = f"{first.text} ({first.file} {first.key}) - {second.text} ({second.file} {second.key})"
        if any(c.sign == "unknown" for c in cands):
            c = next(c for c in cands if c.sign == "unknown")
            first, second = c.derived
            return ScanNumber(n, "AMBIGUOUS", tuple(cands[:MAX_LISTED]), len(cands), None,
                              f"Only the size matches: {first.text} ({first.file} {first.key}) - {second.text} "
                              f"({second.file} {second.key}) = {c.value}; the sign of {n.text} could not be "
                              "checked. Name both sides in the sentence, or bind the number to its source.",
                              ("derived",))
        return ScanNumber(n, "NO_SOURCE", (), 0, None,
                          f"Only the size matches, with the opposite sign: as the sentence names them, "
                          f"{shown} = {c.value}, but the report has {n.text}. Check which is subtracted from "
                          "which.")

    def bound(self, n: Number) -> ScanNumber:
        """A literal written as a bound (p < 0.001, at least 90%): values
        that satisfy it within a factor of ten are candidates; a value that
        rounds to the bound but breaks it is reported, never matched."""
        rel, x = n.relation, n.value
        word = _BOUND_WORDS[rel]
        sat: dict[tuple, Candidate] = {}
        broken: dict[tuple, Candidate] = {}
        with localcontext(_CTX):
            for scale in SCALES:
                lo, hi = _bounds(x, n.exponent, scale)
                for leaf in self.index.between(lo, hi):
                    if scale != 1 and not _fraction(leaf):
                        continue
                    if (any(_rounds_to(leaf.value, scale, x, n.exponent, r) for r in (ROUND_HALF_UP, ROUND_HALF_EVEN))
                            and not _holds(leaf.value * scale, rel, x)):
                        broken.setdefault((leaf.file, leaf.key), Candidate(leaf.file, leaf.key, leaf.text, scale))
                if x == 0:
                    continue
                if rel in ("<", "<="):
                    ends = (x / 10, x) if x > 0 else (x * 10, x)
                else:
                    ends = (x, x * 10) if x > 0 else (x, x / 10)
                for leaf in self.index.between(ends[0] / scale, ends[1] / scale):
                    if scale != 1 and not _fraction(leaf):
                        continue
                    if _holds(leaf.value * scale, rel, x):
                        sat.setdefault((leaf.file, leaf.key), Candidate(leaf.file, leaf.key, leaf.text, scale))
        sat_list = sorted(sat.values(), key=lambda c: (c.file, c.key, c.scale))
        broken_list = sorted(broken.values(), key=lambda c: (c.file, c.key, c.scale))
        breaks = ""
        if broken_list:
            b = broken_list[0]
            more = f" (and {len(broken_list) - 1} more)" if len(broken_list) > 1 else ""
            breaks = f" {b.value} at {b.where()}{more} rounds to {n.text} but is not {word} {n.text}."
        k = len(sat_list)
        if k == 1 and not broken_list:
            c = sat_list[0]
            return ScanNumber(n, "MATCH", (c,), 1, None,
                              f"{c.value} at {c.where()} is {word} {n.text}; a search candidate only (values "
                              "within a factor of ten were searched).", ("bound",))
        if k:
            shown = "; ".join(c.where() for c in sat_list[:3]) + (f"; and {k - 3} more" if k > 3 else "")
            return ScanNumber(n, "AMBIGUOUS", tuple(sat_list[:MAX_LISTED]), k, None,
                              f"{k} artifact values are {word} {n.text} (within a factor of ten): {shown}.{breaks}"
                              " Name the run, split or key in the report, or bind the number to its source.",
                              ("bound",))
        return ScanNumber(n, "NO_SOURCE", (), 0, None,
                          f"No artifact value is {word} {n.text} within a factor of ten.{breaks}")

    def decide(self, n: Number, cands: list[Candidate]) -> ScanNumber:
        k = len(cands)
        listed = tuple(cands[:MAX_LISTED])
        warnings = []
        crowd = self.crowded(n)
        chance = crowd >= COINCIDENCE_COUNT
        if k == 1:
            status = "MATCH"
            notes = [f"Found at {cands[0].where()}: {cands[0].value}."]
        elif chance:
            status = "MATCH"
            notes = [f"{k} artifact values round to {n.text}."]
        else:
            status = "AMBIGUOUS"
            shown = "; ".join(c.where() for c in cands[:3]) + (f"; and {k - 3} more" if k > 3 else "")
            notes = [f"{k} artifact values round to {n.text}: {shown}. "
                     "Name the run, split or key in the report, or bind the number to its source."]
        if chance:
            warnings.append("chance")
            notes.append(f"Precision warning: {crowd} artifact values lie close to {n.text}, so a match is likely "
                         "by chance; give more digits or bind it to its source.")
        self._tail(cands, notes, warnings)
        return ScanNumber(n, status, listed, k, None, " ".join(notes), tuple(warnings))

    def decide_derived(self, n: Number, cands: list[Candidate]) -> ScanNumber:
        """A derived candidate is MATCH only when it is the one difference
        that rounds to the literal and differences are not crowded there;
        otherwise AMBIGUOUS (the coincidence rule never applies to them)."""
        k = len(cands)
        c = cands[0]
        first, second = c.derived
        notes = [f"Derived: {first.text} ({first.file} {first.key}) - {second.text} ({second.file} {second.key}) "
                 f"= {c.value}" + (", x100" if c.scale == 100 else "") + "; a search candidate only."]
        warnings = ["derived"]
        crowd = self.crowded(n, derived=True)
        chance = crowd >= COINCIDENCE_COUNT
        status = "MATCH" if k == 1 and not chance else "AMBIGUOUS"
        if k > 1:
            shown = "; ".join(f"{x.file} {x.key}" for x in cands[:3]) + (f"; and {k - 3} more" if k > 3 else "")
            notes.append(f"{k} differences round to {n.text}: {shown}. Name both sides in the report, or bind the "
                         "number to its source.")
        if chance:
            warnings.append("chance")
            notes.append(f"Precision warning: {crowd} differences of two values lie close to {n.text}, so this "
                         "match is likely by chance; give more digits or bind it to its source.")
        self._tail(cands, notes, warnings)
        return ScanNumber(n, status, tuple(cands[:MAX_LISTED]), k, None, " ".join(notes), tuple(warnings))

    @staticmethod
    def _tail(cands: list[Candidate], notes: list[str], warnings: list[str]) -> None:
        if any(c.half_even_only for c in cands):
            warnings.append("half-even")
            notes.append("Matches only when halves round to even; say which rounding the report uses.")
        if len(cands) > MAX_LISTED:
            notes.append(f"The first {MAX_LISTED} of {len(cands)} candidates are listed.")


def _note(s: ScanNumber, extra: str) -> ScanNumber:
    return ScanNumber(s.number, s.status, s.candidates, s.total_candidates, s.near, f"{s.note} {extra}".strip(),
                      s.warnings)


def _shown(path) -> str:
    text = str(path)
    return text.replace(os.sep, "/") if os.sep != "/" else text


def scan_report(report, against, *, all_numbers: bool = False, root=None, exclude=()) -> ScanResult:
    """Scan one report against artifact paths and return the result.

    `report` is a path to a Markdown or LaTeX file; `against` a list of
    directories or files.  Relative paths are taken from `root` when given
    (artifact paths are then shown relative to it), else from the working
    directory.  `exclude` holds globs of artifact paths to leave out,
    matched against the path relative to each `against` entry (see
    `artifacts`); excluded files are counted as skipped.  With
    `all_numbers`, context numbers are checked too.  Nothing is written.
    Raises ScanError when a path is missing, an exclude glob is not valid
    or the report cannot be read.
    """
    if isinstance(against, (str, Path)):
        against = [against]
    if not against:
        raise ScanError("give at least one --against directory with the run outputs")
    path = Path(report)
    if root is not None and not path.is_absolute():
        path = Path(root) / path
    if not path.is_file():
        raise ScanError(f"{_shown(report)} is not a file")
    try:
        found = extract_file(path)
        index = ArtifactIndex.build(against, root=root, exclude=exclude)
    except (ReportFormatError, ArtifactError) as e:
        raise ScanError(str(e)) from None
    except OSError as e:
        raise ScanError(f"{_shown(report)} could not be read ({e.strerror or e})") from None
    scanner = _Scanner(index)
    numbers = []
    for n in found:
        if n.result_like or all_numbers:
            numbers.append(scanner.check(n))
        else:
            numbers.append(ScanNumber(n, "CONTEXT", note=f"Not checked: {n.reason}."))
    # Differences across runs are formed only between values that other
    # report numbers match on their own ("differences of two matched means").
    scanner.matched = frozenset((c.file, c.key) for s in numbers
                                if s.status in ("MATCH", "AMBIGUOUS") and not s.warnings for c in s.candidates)
    for i, s in enumerate(numbers):
        if s.status in ("NEAR", "NO_SOURCE") and s.number.cue and not s.number.relation:
            numbers[i] = scanner.check_derived(s.number)
    d = scanner._diffs
    return ScanResult(_shown(report), [_shown(a) for a in against], numbers, index,
                      d.too_large if d else 0, d.over_budget if d else 0,
                      tuple([exclude] if isinstance(exclude, str) else exclude))


# --- plain-text output -------------------------------------------------------

LABELS = {"MATCH": "MATCH", "AMBIGUOUS": "AMBIGUOUS", "STALE": "STALE", "NEAR": "NEAR",
          "NO_SOURCE": "NO SOURCE", "CONTEXT": "CONTEXT"}
_STYLE = {"MATCH": "good", "AMBIGUOUS": "warn", "STALE": "bad", "NEAR": "warn", "NO_SOURCE": "bad"}
_ORDER = ("NO_SOURCE", "STALE", "NEAR", "AMBIGUOUS", "MATCH")
# Short names, singular and plural, for the reasons a number is context.
_SHORT = {"looks like a year": ("year", "years"),
          "a reference to a section, figure, table or equation": ("reference", "references"),
          "a count (seeds, runs, samples, ...)": ("count", "counts"),
          "a setting or sample size, not a result": ("setting", "settings"),
          "a citation": ("citation", "citations"), "inside a code block": ("in code", "in code"),
          "inline code": ("in code", "in code"),
          "a whole number outside the results sections": ("whole number outside the results",
                                                          "whole numbers outside the results"),
          "a version number": ("version", "versions"), "a date or time": ("date", "dates"),
          "a link or file path": ("in a path or link", "in paths or links"),
          "a heading number": ("heading number", "heading numbers"), "a list number": ("list number", "list numbers"),
          "a table header": ("in a table header", "in table headers"), "front matter": ("in front matter",) * 2,
          "an HTML comment": ("in a comment", "in comments"),
          "a math index": ("math index", "math indices"),
          "part of a formula": ("in a formula", "in formulas"),
          "a power in a formula": ("power", "powers"),
          "inside a drawing": ("in a drawing", "in drawings"),
          "a confidence level": ("confidence level", "confidence levels"),
          "degrees of freedom": ("degrees of freedom", "degrees of freedom")}
MATCHES_SHOWN = 5


def _plural(n: int, word: str) -> str:
    return f"{n:,} {word}" + ("" if n == 1 else "s")


def render_text(result: ScanResult, *, all_numbers: bool = False) -> str:
    """The human output of `cribrate scan`: a summary line, one short table
    per status (problems first), the counts, and the next step."""
    from .render import style, width, wrap

    lines = []
    counts = result.counts
    total = len(result.numbers)
    checked = total - counts["CONTEXT"]
    head = (f"{result.report}: {_plural(total, 'number')}, {checked:,} "
            + ("checked" if all_numbers else "look like results"))
    if counts["CONTEXT"]:
        kinds: dict[str, int] = {}
        for n in result.numbers:
            if n.status == "CONTEXT":
                label = _SHORT.get(n.number.reason, ("other", "other"))
                kinds[label] = kinds.get(label, 0) + 1
        ranked = sorted(kinds.items(), key=lambda kv: (-kv[1], kv[0]))
        top = ", ".join(f"{v} {name[0] if v == 1 else name[1]}" for name, v in ranked)
        head += f" (others: {top}; --all checks them too)"
    lines.append(wrap(head))
    index = result.index
    counters = f"; {index.counters:,} counters (iter, step, seed, ...) not used" if index.counters else ""
    read = (f"Searched {_plural(len(index.files), 'file')} under {', '.join(result.against)} "
            f"({_plural(len(index.leaves), 'value')}{counters}).")
    if index.skipped:
        why = ", ".join(f"{v} {k}" for k, v in index.skip_summary().items())
        read += f" Skipped {_plural(len(index.skipped), 'path')}: {why}."
    if result.derived_too_large:
        n = result.derived_too_large
        read += (f" {_plural(n, 'group')} of more than {MAX_GROUP} values {'was' if n == 1 else 'were'} not "
                 "searched for differences.")
    if result.derived_over_budget:
        n = result.derived_over_budget
        read += (f" {_plural(n, 'group')} {'was' if n == 1 else 'were'} left out once the limit of "
                 f"{MAX_DIFFERENCES:,} differences was reached.")
    lines.append(wrap(read))
    for note in index.notes:
        lines.append(wrap(f"Note: {note.path}: {note.reason}."))

    for status in _ORDER:
        rows = [n for n in result.numbers if n.status == status]
        if not rows:
            continue
        if status != "MATCH" or all_numbers:
            shown = rows
        else:  # a match with a warning is always listed; plain matches up to MATCHES_SHOWN
            room = max(0, MATCHES_SHOWN - sum(1 for r in rows if r.warnings))
            plain = {id(r) for r in [r for r in rows if not r.warnings][:room]}
            shown = [r for r in rows if r.warnings or id(r) in plain]
        lines.append("")
        lines.append(style(f"{LABELS[status]} ({len(rows)})", _STYLE[status]))
        loc_w = max(len(f"{r.number.line}:{r.number.col}") for r in shown)
        txt_w = min(NUMBER_SHOWN, max(len(r.number.text) for r in shown))
        for r in shown:
            loc = f"{r.number.line}:{r.number.col}"
            text = r.number.text if len(r.number.text) <= txt_w else r.number.text[:txt_w - 3] + "..."
            prefix = f"  {loc:<{loc_w}}  {text:<{txt_w}}  "
            lines.append(wrap(r.note, indent=len(prefix), label=prefix))
            if status != "MATCH" or r.warnings:
                ctx = r.number.context
                room = max(20, width() - len(prefix) - 2)
                if len(ctx) > room:
                    ctx = ctx[:room - 3] + "..."
                lines.append(style(" " * len(prefix) + f'"{ctx}"', "dim"))
        if len(shown) < len(rows):
            lines.append(f"  ... and {len(rows) - len(shown)} more MATCH (--json lists every number)")

    lines.append("")
    lines.append("  ".join(f"{LABELS[s]} {counts[s]}" for s in STATUSES if s != "CONTEXT")
                 + (f"  (not checked: {counts['CONTEXT']})" if counts["CONTEXT"] else ""))
    warned = sum(1 for n in result.numbers if n.status == "MATCH" and n.precision_warning)
    lines.append(wrap((f"{warned} of {counts['MATCH']} MATCH {'carries' if warned == 1 else 'carry'} a precision "
                       f"warning: {'it' if warned == 1 else 'they'} may match by chance. " if warned else "")
                      + "These are leads, not verdicts: a match found by searching shows only that the value "
                      "exists somewhere in the artifacts."))
    against = " ".join([f"--against {a}" for a in result.against]
                       + [f"--exclude '{g}'" if set(g) & set("*?[ ") else f"--exclude {g}" for g in result.exclude])
    if result.flagged:
        step = (f"fix or source the {_plural(len(result.flagged), 'flagged number')}, or give the list to the "
                f"agent that wrote the report: cribrate scan {result.report} {against} --json")
    elif checked:
        step = ("nothing flagged. To keep checking these numbers as the work changes, bind them in a claim: "
                "cribrate init")
    else:
        step = f"nothing looked like a result; to check every number: cribrate scan {result.report} {against} --all"
    lines.append(wrap("Nothing written. " + style("Next: ", "bold") + step))
    return "\n".join(lines)
