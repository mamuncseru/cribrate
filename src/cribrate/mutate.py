"""Small meaning-changing edits ("mutants") of code, formal statements and
mathematical prose.

They serve two purposes.  Run against a deterministic checker (a test
suite, a proof assistant) they show which lines nothing pins down: a mutant
that survives marks text whose meaning no machine has constrained.  Shown
to a reviewer model without warning, they measure how often that reviewer
notices an error that is really there.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass

_REL = re.compile(r"(?<![-=<>:|!~∣])(<=|>=|==|!=|≤|≥|≠|<|>)(?![-=<>|;])")
_ARITH = re.compile(r"(?<=\s)([+\-*])(?=\s)")
_INT = re.compile(r"(?<![\w.^_{\\])(\d+)(?![\w.}])")
_WORDS = [("at most", "at least"), ("less than", "greater than"), ("upper", "lower"),
          ("increasing", "decreasing"), ("necessary", "sufficient"), ("maximum", "minimum"),
          ("∧", "∨"), ("∀", "∃"), ("True", "False"), ("⊆", "⊇"), ("∩", "∪"),
          (" and ", " or "), ("max(", "min(")]
_ONE_WAY = [("\\leq", "<"), ("\\geq", ">"), ("\\le ", "< "), ("\\ge ", "> ")]
_COMMENT = ("#", "--", "//", "%")


@dataclass(frozen=True)
class Mutant:
    path: str
    line: int          # 1-based
    col: int
    old: str
    new: str

    def apply(self, text: str) -> str:
        lines = text.split("\n")
        s = lines[self.line - 1]
        assert s[self.col:self.col + len(self.old)] == self.old
        lines[self.line - 1] = s[:self.col] + self.new + s[self.col + len(self.old):]
        return "\n".join(lines)

    def describe(self) -> str:
        return f"{self.path}:{self.line}: `{self.old}` -> `{self.new}`"


def _relation(tok: str, unicode_style: bool) -> str:
    return {"<=": "<", ">=": ">", "≤": "<", "≥": ">", "==": "!=", "!=": "==", "≠": "=",
            "<": "≤" if unicode_style else "<=", ">": "≥" if unicode_style else ">="}[tok]


def mutants(path: str, text: str, lines: tuple[int, int] | None = None) -> list[Mutant]:
    """Every single-token mutant of the text, skipping comments and blank lines."""
    out, in_block = [], None
    uni = "≤" in text or "≥" in text
    for no, s in enumerate(text.split("\n"), 1):
        stripped = s.strip()
        # block comments and docstrings: Python triple quotes, Lean /- -/
        if in_block:
            if in_block in s:
                in_block = None
            continue
        opened = None
        for mark, close in (('"""', '"""'), ("'''", "'''"), ("/-", "-/")):
            if stripped.startswith(mark):
                opened = (mark, close)
                break
        if opened:
            if opened[1] not in stripped[len(opened[0]):]:
                in_block = opened[1]
            continue
        if not stripped or stripped.startswith(_COMMENT):
            continue
        if lines and not lines[0] <= no <= lines[1]:
            continue
        code = s
        for m in _REL.finditer(code):
            out.append(Mutant(path, no, m.start(1), m.group(1), _relation(m.group(1), uni)))
        for m in _ARITH.finditer(code):
            out.append(Mutant(path, no, m.start(1), m.group(1), {"+": "-", "-": "+", "*": "+"}[m.group(1)]))
        for m in _INT.finditer(code):
            out.append(Mutant(path, no, m.start(1), m.group(1), str(int(m.group(1)) + 1)))
        for a, b in _WORDS:
            for old, new in ((a, b), (b, a)):
                for m in re.finditer(re.escape(old), code):
                    out.append(Mutant(path, no, m.start(), old, new))
        for old, new in _ONE_WAY:
            for m in re.finditer(re.escape(old), code):
                out.append(Mutant(path, no, m.start(), old, new))
    # one mutant per position
    seen, uniq = set(), []
    for m in out:
        if (m.line, m.col) not in seen:
            seen.add((m.line, m.col))
            uniq.append(m)
    return uniq


def choose(all_mutants: list[Mutant], n: int, seed: str) -> list[Mutant]:
    """A reproducible sample of at most n mutants, spread over distinct lines first."""
    rng = random.Random(seed)
    pool = list(all_mutants)
    rng.shuffle(pool)
    picked, lines = [], set()
    for m in pool:
        if len(picked) < n and (m.path, m.line) not in lines:
            picked.append(m)
            lines.add((m.path, m.line))
    for m in pool:
        if len(picked) < n and m not in picked:
            picked.append(m)
    return sorted(picked, key=lambda m: (m.path, m.line, m.col))
