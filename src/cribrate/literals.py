"""Find the numbers in a report and decide which ones look like results.

`scan` (design section 7.3) needs, for every numeric literal in a report,
where it is (line and column), how precisely it was written (that decides
what counts as a match), and whether it looks like a result or like context
(a year, a section number, a citation, a sample size).  This module does
only that; it reads no artifacts and gives no verdicts.

Reading rules, all deterministic and independent of locale:

- A literal is an optional sign, digits with optional thousands separators
  (``1,234``), an optional fraction, an optional exponent (``1.2e-3``) and
  an optional ``%``.  Numbers glued to words are not literals: ``GPT-4``,
  ``ResNet50``, ``v0.2``, ``s1``, ``3rd``, ``13B``, ``128K``.  A glued unit
  is fine: ``12ms``, ``45s`` and ``80GB`` are read as 12, 45 and 80, never
  as a prefix of their digits.
- ``2.3 \\times 10^{-7}``, ``2.3 × 10^-7`` and ``2.3·10⁻⁷`` are one literal,
  read like ``2.3e-7``.  In formulas, ``\\%`` is ``%`` and ``\\pm`` is
  ``±``; sub- and superscripts (``R^2``, ``F_{1}``, ``\\chi^2(2)``) are
  context, not results, and so are degrees of freedom (``t(58)``,
  ``F(1, 58)``).
- A literal right after ``<``, ``<=``, ``≤``, ``\\leq``, ``less than``, ``at least``,
  ... is a bound: `Number.relation` says which, and scan tests the
  inequality instead of rounding.
- ``0.91 ± 0.02`` (also ``+/-`` and ``+-``) gives two numbers: the value and
  its uncertainty.  ``0.91-0.93``, ``0.91–0.93`` and ``0.91 to 0.93`` give
  two numbers, the endpoints of a range.  Each is checked on its own.
- Precision is the literal's own: ``0.910`` has three decimals, ``1,200``
  has none.
- Columns count Unicode code points from 1; a tab counts as one.  Lines end
  at ``\\n``, ``\\r\\n`` or ``\\r``, so Windows reports give the same
  positions as Unix ones.

Result-like by default: numbers with decimals, ``%`` or ``±``; numbers in
tables and figure or table captions; and any number in a section whose
heading names the abstract, results, discussion, conclusion, evaluation,
experiments or findings (a report with no headings counts as all results).
Subsections inherit it, except from the document title (the only heading
at the top level), which passes it on only when it names results, findings,
conclusions or discussion; a setup, methods, configuration, environment or
hardware section is never results.
Context, shown but not flagged: years 1900 to 2100, references (Section 3,
Eq. (2), Figure 4, Table 1, ...), citation brackets, inline code, code
blocks, links, dates, list and heading numbers, confidence levels (the
95 in ``95% CI``), settings (``n = 12``,
``lr = 3e-4``, ``batch size 128``), counts (``3 seeds``, ``100 epochs``),
version numbers, and whole numbers outside the results sections.

Markdown (``.md``, ``.txt``) and LaTeX (``.tex``, ``.ltx``, ``.latex``)
are read; formats plug in through `EXTRACTORS` (one function from text to
numbers per file suffix).  LaTeX is turned into plain text first, with the
position of every character in the ``.tex`` file kept, and then read with
the same rules (see `extract_latex`):

- The preamble, ``%`` comments (not ``\\%``) and ``comment`` environments
  are left out, and so are labels, figure file names and layout commands.
- ``\\section`` to ``\\subparagraph`` and the ``abstract`` environment play
  the part of Markdown headings.  ``tabular`` cells (``&``, ``\\\\``) are
  table cells; rows above the first rule with rows on both sides
  (``\\midrule``, ``\\hline``) are the header.  ``\\caption`` is a caption.
- ``1{,}304``, ``12\\,345`` and ``4~600`` are thousands; ``\\pm``, ``\\%``,
  ``\\times 10^{k}``, ``\\le``/``\\ge``, ``\\num{}``, ``\\SI{}{}`` and
  ``\\qty{}{}`` (siunitx; ``\\percent`` is ``%``) are read as in prose.
- In ``$...$``, ``\\(...\\)``, ``\\[...\\]`` and equation environments,
  decimals are read; sub- and superscripts (``x_1``, ``\\mathbb{F}_2``) are
  context, and so are whole numbers that are powers (``2^{n}``), parts of
  fractions and roots (``\\tfrac12``, ``\\sqrt{2}``) or parts of a larger
  formula (``(0,1)``, ``2\\ell+1``).  A formula that is a number alone
  (``$390$``) is read like prose.
- ``\\ref``, ``\\eqref``, ``\\cref`` and the like are references; ``\\cite``
  and the bibliography are citations; ``verbatim``, ``lstlisting`` and
  ``\\verb`` are code; TikZ pictures are drawings.  All are context.
- The literal is reported as written in the ``.tex`` (``1{,}304``), with
  the precision of what it says; lines and columns count in the ``.tex``.

Not handled: macros other than simple aliases of Greek letters, ``\\input``
files (only the given file is read), and numbers built by commands.
"""

from __future__ import annotations

import bisect
import functools
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Callable

# Roles of a number inside a larger expression.
VALUE, UNCERTAINTY, RANGE_LOW, RANGE_HIGH = "value", "uncertainty", "range-low", "range-high"


@dataclass(frozen=True)
class Number:
    """One numeric literal in a report.

    `value` is the literal as written (a ``%`` is not applied: ``94.2%`` has
    value 94.2 and `percent` set); `exponent` is its quantum, -1 for
    ``94.2``.  `result_like` is False for context, and `reason` says why.
    `cue` is a comparison word next to it ("improves", "over", ...), which
    makes scan also try differences of two artifact values.  `relation`
    is "<", "<=", ">" or ">=" when the literal is a bound (``p < 0.001``,
    ``at least 90%``), else empty.
    """

    text: str
    value: Decimal
    exponent: int
    line: int
    col: int
    context: str
    percent: bool = False
    role: str = VALUE
    result_like: bool = True
    reason: str = ""
    cue: str = ""
    in_table: bool = False
    relation: str = ""

    @property
    def decimals(self) -> int:
        """Digits after the decimal point (0 for whole numbers)."""
        return max(0, -self.exponent)

    @property
    def significant(self) -> int:
        """Significant digits as written (``0.0120`` has 3, ``0`` has 1)."""
        digits = self.value.as_tuple().digits
        return max(1, len(digits) - next((i for i, d in enumerate(digits) if d), len(digits) - 1))


# --- tokens -----------------------------------------------------------------

# Units that may be glued to a number without making it part of a name:
# 12ms, 45s, 80GB, 3.5GHz.  Magnitude letters (13B, 128K, 7M) are not
# units: such a number is a model size or a setting, and is not read.
_UNITS = (r"(?:ms|s|sec|secs|us|µs|μs|ns|min|mins|h|hr|hrs|[KMGTP]i?B|kB|[kMG]?Hz|fps|"
          r"[km]?W|kWh|[km]?J|mA|mV|V|°C|°F|ppm|bps|[kMG]bps|x)")
_TOKEN = re.compile(rf"""
    (?<![\w.])(?<![^\W\d]-)                 # not glued to a word: GPT-4, v0.2, s1
    (?P<sign>±[ \t]*|[+\-])?
    (?P<body>\d{{1,3}}(?:,\d{{3}})+(?!\d)(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)
    (?P<exp>[eE][+\-]?\d+)?
    (?!\d)                                  # the body never stops inside a run of digits
    (?P<pct>[ \t]?%)?
    (?!\.\d)(?!,\d{{3}})                    # not a version 3.5.1, not half a thousands group
    (?!(?!{_UNITS}\b)[^\W\d_])              # not 3rd or 8B; 3x and 12ms are fine
    """, re.VERBOSE)


@dataclass(frozen=True)
class Token:
    """A literal found by `tokens`: its span in the line and its parts."""

    start: int
    end: int
    sign: str
    body: str
    exp: str
    percent: bool
    body_start: int = -1

    def decimal(self) -> Decimal:
        """The value as written, with sign and exponent, without the ``%``."""
        sign = "-" if self.sign == "-" else ""
        return Decimal(sign + self.body.replace(",", "") + self.exp)


def _normalise(line: str) -> str:
    """Same-length copy of `line` with sign spellings unified, so that
    columns in the copy are columns in the original."""
    return (line.replace("+/-", "±  ").replace("+-", "± ").replace("\\pm", "±  ").replace("\\%", " %")
            .replace("\u2212", "-").replace("\u00a0", " ").replace("\u202f", " "))


# Scientific notation written out: 2.3 \times 10^{-7}, 2.3 × 10^-7, 2.3·10⁻⁷.
_SUPERSCRIPTS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻", "0123456789+-")
_SCIENTIFIC = re.compile(r"""
    (?<![\w.])(?<![^\W\d]-)
    (?P<sign>[+\-])?
    (?P<body>\d+(?:\.\d+)?|\.\d+)
    [ \t]*(?:\\times|\\cdot|×|·|⋅|x)[ \t]*10[ \t]*
    (?:\^[ \t]*(?:\{[ \t]*(?P<e1>[+\-]?[ \t]*\d+)[ \t]*\}|(?P<e2>[+\-]?\d+))|(?P<sup>[⁺⁻]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+))
    """, re.VERBOSE)


def tokens(line: str) -> list[Token]:
    """Every numeric literal in one line of text, left to right."""
    norm = _normalise(line)
    found = []
    spans = []
    for m in _SCIENTIFIC.finditer(norm):
        exp = m.group("e1") or m.group("e2") or m.group("sup").translate(_SUPERSCRIPTS)
        found.append(Token(m.start(), m.end(), m.group("sign") or "", m.group("body"),
                           "e" + re.sub(r"[ \t]", "", exp), False, m.start("body")))
        spans.append((m.start(), m.end()))
    for m in _TOKEN.finditer(norm):
        if any(s <= m.start() < e for s, e in spans):
            continue
        sign = (m.group("sign") or "").strip()
        found.append(Token(m.start(), m.end(), sign, m.group("body"), m.group("exp") or "", bool(m.group("pct")),
                           m.start("body")))
    found.sort(key=lambda t: t.start)
    return found


_PLAIN = re.compile(r"(?<![\w.])[+\-]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+\-]?\d+)?(?![\w.]*\d)")


def plain_numbers(text: str) -> list[str]:
    """The numbers in machine output such as a notebook cell's text, as
    written (no thousands separators, no percent signs)."""
    return _PLAIN.findall(text)


def parse_decimal(text: str) -> Decimal | None:
    """`text` as a finite Decimal, or None if it is not a plain number.
    Accepts a sign, an exponent and a trailing ``%`` (not applied)."""
    t = text.strip().replace("\u2212", "-")
    if t.endswith("%"):
        t = t[:-1].rstrip()
    if not re.fullmatch(r"[+\-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+\-]?\d+)?", t):
        return None
    try:
        d = Decimal(t)
    except InvalidOperation:  # pragma: no cover - the pattern already excludes this
        return None
    return d if d.is_finite() else None


# --- classification rules ----------------------------------------------------

_RESULT_HEADING = re.compile(
    r"(?i)\b(abstract|results?|discussion|conclusions?|summary|findings?|evaluation|experiments?|"
    r"ablations?|performance|outcomes?|tl;?dr)\b")
# A document title passes results status on only when it names results
# itself; "Experiment report" or "Benchmark Performance Report" do not.
_TITLE_RESULT = re.compile(r"(?i)\b(results?|findings?|conclusions?|discussion|outcomes?)\b")
# Sections that describe the setup are never results, whatever encloses them.
_SETUP_HEADING = re.compile(
    r"(?i)\b(set-?up|methods?|methodology|configurations?|config|environment|hardware|implementation|"
    r"hyper-?parameters|reproducibility|training details|materials)\b")


def _heading_results(text: str, inherited: bool, title: bool) -> bool:
    """Whether a heading starts a results section: by its own words (the
    later of a results word and a setup word wins, so "Experimental setup"
    is not results), else by what encloses it."""
    own = _TITLE_RESULT if title else _RESULT_HEADING
    res = [m.start() for m in own.finditer(text)]
    setup = [m.start() for m in _SETUP_HEADING.finditer(text)]
    if res or setup:
        return max(res, default=-1) > max(setup, default=-1)
    return inherited

_REFERENCE = re.compile(
    r"(?i)(?:\b(?:sections?|secs?\.?|eqs?\.?|equations?|figs?\.?|figures?|tables?|tabs?\.|appendix|appendices|"
    r"algorithms?|alg\.|theorems?|thm\.|lemmas?|corollar(?:y|ies)|definitions?|def\.|propositions?|prop\.|"
    r"chapters?|ch\.|pages?|pp?\.|lines?|footnotes?|steps?|items?|claims?|rows?|columns?|"
    r"listings?|panels?|exhibits?|notes?|parts?|issues?|PR|tasks?\s+(?:no\.?|number))|§)\s*\(?\s*$")

_SETTING = re.compile(
    r"(?i)(?:\b(?:learning[ -]rate|lr|batch[ -]size|bs|weight[ -]decay|wd|dropout|momentum|warm-?up(?:[ -]steps)?|"
    r"temperature|top[ -]?[pk]|beam(?:[ -]size)?|epochs?|(?:random[ -])?seeds?|hidden[ -](?:size|dim)|"
    r"embed(?:ding)?[ -](?:size|dim)|d_model|layers|heads|patience|max(?:imum)?[ -](?:length|len|steps|tokens)|"
    r"context[ -]length|alpha|beta|gamma|lambda|epsilon|rank)\s*(?:=|:|≈|of|is|was|set to)?"
    r"|(?:\b[nNkK]|[αβγλεη])\s*(?:=|:|≈))\s*$")

_COUNT = re.compile(
    r"(?i)^\s*(?:random\s+|independent\s+|different\s+|separate\s+|training\s+|evaluation\s+)?"
    r"(?:seeds?|runs?|repeats?|repetitions?|trials?|folds?|epochs?|steps?|iterations?|GPUs?|TPUs?|nodes?|"
    r"workers?|layers?|heads?|models?|datasets?|tasks?|participants?|subjects?|patients?|samples?|examples?|"
    r"images?|items?|rounds?|batches?|replicates?|annotators?|raters?|questions?|prompts?|tokens?|"
    r"parameters?|params?|checkpoints?|splits?|classes|categories|languages?|benchmarks?|times)\b")

_VERSION = re.compile(r"(?i)\b(?:version|ver\.|python|pytorch|torch|cuda|cudnn|numpy|jax|tensorflow|"
                      r"release|node|java|gcc|clang|lean|ubuntu|macos|windows|iso|ieee|rfc|utf)\s*-?\s*$")

_RELATION = re.compile(
    r"(?i)(?:(?<![<\-=])(?P<op><=|>=|<|>|≤|≥|⩽|⩾)|\\(?P<tex>leq?|geq?|lt|gt|leqslant|geqslant)(?![A-Za-z])|"
    r"&(?P<html>lt|gt|le|ge);|\b(?P<word>(?:less|fewer|smaller|lower|greater|more|larger|higher)\s+than|below|"
    r"above|exceed(?:s|ed|ing)?|at\s+(?:least|most)|no\s+(?:more|less|fewer)\s+than))[ \t$]*$")
_RELATION_WORDS = {"less": "<", "fewer": "<", "smaller": "<", "lower": "<", "below": "<",
                   "greater": ">", "more": ">", "larger": ">", "higher": ">", "above": ">",
                   "exceed": ">", "at least": ">=", "at most": "<=", "no more": "<=", "no less": ">=",
                   "no fewer": ">="}
_RELATION_SIGNS = {"≤": "<=", "⩽": "<=", "≥": ">=", "⩾": ">=", "lt": "<", "le": "<=", "leq": "<=",
                   "leqslant": "<=", "gt": ">", "ge": ">=", "geq": ">=", "geqslant": ">="}


def _relation(before: str) -> str:
    """The comparison a literal is a bound of, from the text just before
    it: "<", "<=", ">" or ">="; empty when it is not a bound."""
    m = _RELATION.search(before)
    if not m or (m.group("op") and not before[:m.start()].strip(" \t>")):  # a blockquote marker
        return ""
    if m.group("word"):
        w = " ".join(m.group("word").lower().split())
        return next(v for k, v in _RELATION_WORDS.items() if w.startswith(k))
    sign = m.group("op") or (m.group("tex") or m.group("html")).lower()
    return _RELATION_SIGNS.get(sign, sign)


_CUE_BEFORE = re.compile(
    r"(?i)(?:\b(?P<word>improve[sd]?|improving|improvement|gains?|gained|over|vs|versus|(?:higher|lower|better|"
    r"worse|greater|smaller|more|less)\s+than|outperform\w*|beats?|drops?|dropped|falls?|fell|reduc\w+|"
    r"increase[sd]?|decrease[sd]?|differences?|delta|margin|lift|boost\w*|ahead)\b|(?P<delta>Δ))[^.;]{0,40}$")
_CUE_AFTER = re.compile(
    r"(?i)^[\s-]*(?:%\s*)?(?P<unit>(?:percentage[ -])?points?|pp|p\.p\.|pts?)\b|"
    r"^[^.;]{0,30}?\b(?P<word>improvement|gain|higher|lower|better|worse|over|vs|than|drop|"
    r"increase|decrease|reduction|difference)\b")

_MASKS = (
    ("inline code", re.compile(r"(`+)(?:(?!\1).)+?\1")),
    ("a link or file path", re.compile(r"\]\([^)\s]*(?:\s+\"[^\"]*\")?\)|<?https?://\S+|"
                                       r"\b[\w.\-]*[A-Za-z][\w.\-]*(?:/[\w.\-]+)+/?")),
    ("a citation", re.compile(r"\[(?:\d+(?:\s*[,–\-]\s*\d+)*|@[^\]]*|\^[^\]]*)\]")),
    ("a date or time", re.compile(r"\b\d{4}-\d{2}-\d{2}"
                                  r"(?:[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+\-]\d{2}:?\d{2})?)?\b|"
                                  r"\b\d{1,2}:\d{2}(?::\d{2})?\b|\b\d{1,2}/\d{1,2}/\d{2,4}\b")),
    ("an HTML comment", re.compile(r"<!--.*?-->")),
    # Sub- and superscripts of a symbol, and the degrees of freedom after
    # one: R^2, F_{1}, \chi^2(2), x_{ij}^{2}.
    ("a math index", re.compile(r"(?<=[A-Za-z}\)\]])(?:[\^_](?:\{[^{}]*\}|[+\-]?\d+))+"
                                r"(?:\(\s*\d+(?:\s*,\s*\d+)*\s*\))?")),
    # The degrees of freedom of a test statistic: t(58), F(1, 58), χ2(2).
    ("degrees of freedom", re.compile(r"(?<![\w.\\])(?:t|F|H|U|z|χ²?|χ\^?2|chi2|chi\^2)\s*"
                                      r"\(\s*\d+(?:\.\d+)?(?:\s*,\s*\d+(?:\.\d+)?)?\s*\)")),
)

_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_HEADING = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*?))?[ \t#]*$")
_HEADING_NUMBER = re.compile(r"^ {0,3}#{1,6}[ \t]+((?:\d+\.)*\d+\.?)(?=\s)")
_LIST_NUMBER = re.compile(r"^\s*(\d{1,9})[.)](?=\s)")
_TABLE_RULE = re.compile(r"^\s*\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)*\|?\s*$")
_CAPTION = re.compile(r"(?i)^\s*[*_]*\s*(?:figure|fig\.|table|tab\.)\s+\d+[a-z]?\s*[.:|]")
_ABBREVIATIONS = re.compile(
    r"(?i)\b(?:eqs?|figs?|tabs?|secs?|al|e\.g|i\.e|vs|cf|approx|no|ch|pp?|resp|thm|def|prop|alg|ref|st)\.$")
_NUMBERING = re.compile(r"^\W*(?:\d+\.)+$")
_SENTENCE_GAP = re.compile(r"(?<=[.!?])\s+(?=[\"'(\[*_]?[A-Z0-9])")
_LINE_END = re.compile(r"\r\n|\r|\n")

MAX_CONTEXT = 240
_RANGE_GAPS = {"-", "\u2013", "\u2014", "to"}

# Reasons that carry over along a range or list: "Sections 3-4", "2019-2021".
_CONTINUED = {"a reference to a section, figure, table or equation", "looks like a year", "a citation",
              "a setting or sample size, not a result", "a version number"}


def split_lines(text: str) -> list[str]:
    """Lines of `text`, ending at LF, CRLF or CR, without the line ends."""
    lines = _LINE_END.split(text)
    if lines and lines[-1] == "":
        lines.pop()
    return lines


@functools.lru_cache(maxsize=32)
def _sentence_starts(text: str) -> tuple[int, ...]:
    """Where each sentence of `text` starts (computed once per paragraph)."""
    starts = [0]
    for m in _SENTENCE_GAP.finditer(text):
        before = text[max(0, m.start() - 16):m.start()]
        if not (_ABBREVIATIONS.search(before) or _NUMBERING.match(text, 0, m.start())):
            starts.append(m.end())
    return tuple(starts)


def _sentence(line: str, col: int) -> str:
    """The sentence of `line` around position `col` (0-based)."""
    starts = _sentence_starts(line)
    i = bisect.bisect_right(starts, col)
    begin = starts[i - 1]
    end = starts[i] if i < len(starts) else len(line)
    text = line[begin:end].strip()
    if len(text) > MAX_CONTEXT:
        mid = col - begin
        lo = max(0, min(mid - MAX_CONTEXT // 2, len(text) - MAX_CONTEXT))
        tail = "..." if lo + MAX_CONTEXT < len(text) else ""
        text = ("..." if lo else "") + text[lo:lo + MAX_CONTEXT].strip() + tail
    return text


def _is_year(tok: Token) -> bool:
    return (not tok.sign and not tok.exp and not tok.percent and tok.body.isdigit()
            and len(tok.body) == 4 and 1900 <= int(tok.body) <= 2100)


_CONFIDENCE = re.compile(r"(?i)^\s*(?:CI|CrI|HDI|HPDI?|confidence|credible|prediction[ -]interval|"
                         r"highest[ -](?:posterior[ -])?density)\b")


def _is_confidence_level(tok: Token) -> bool:
    """A level such as 95% or 0.95 (before "CI", "confidence", ...)."""
    if tok.sign or tok.exp:
        return False
    v = tok.decimal()
    return 50 <= v < 100 if tok.percent else Decimal("0.5") <= v < 1


def _is_whole(tok: Token) -> bool:
    return "." not in tok.body and not tok.exp and not tok.percent


def _table_lines(lines: list[str], skip: set[int]) -> tuple[set[int], set[int]]:
    """Indexes of GFM table body rows and table header rows."""
    body, header = set(), set()
    i = 0
    while i < len(lines) - 1:
        if (i not in skip and "|" in lines[i] and i + 1 not in skip and "|" in lines[i + 1]
                and _TABLE_RULE.match(lines[i + 1])):
            header.add(i)
            j = i + 2
            while j < len(lines) and j not in skip and "|" in lines[j] and lines[j].strip():
                body.add(j)
                j += 1
            i = j
        else:
            i += 1
    return body, header


def extract_markdown(text: str) -> list[Number]:
    """Every numeric literal in a Markdown report, in reading order, with
    its position, precision and classification (see the module text)."""
    lines = split_lines(text)
    if lines and lines[0].startswith("\ufeff"):
        lines[0] = lines[0][1:]

    # First pass: lines that are not prose (code fences, front matter,
    # multi-line HTML comments), and whether the report has any headings.
    verbatim: dict[int, str] = {}
    fence = ""
    comment = False
    if lines and lines[0].strip() == "---":
        for j in range(1, len(lines)):
            if lines[j].strip() in ("---", "..."):
                for k in range(j + 1):
                    verbatim[k] = "front matter"
                break
    headings: list[tuple[int, int]] = []  # (line index, level)
    for i, line in enumerate(lines):
        if i in verbatim:
            continue
        if fence:
            verbatim[i] = "inside a code block"
            m = _FENCE.match(line)
            closes = m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence)
            if closes and not line.strip()[len(m.group(1)):].strip():
                fence = ""
            continue
        m = _FENCE.match(line)
        if m:
            fence = m.group(1)
            verbatim[i] = "inside a code block"
            continue
        if comment:
            verbatim[i] = "an HTML comment"
            if "-->" in line:
                comment = False
            continue
        if "<!--" in line and "-->" not in line[line.index("<!--"):]:
            comment = True
            verbatim[i] = "an HTML comment"
            continue
        h = _HEADING.match(line)
        if h:
            headings.append((i, len(h.group(1))))
    has_headings = bool(headings)
    # The title: the first heading, when it is the only one at the top level.
    top = min((level for _, level in headings), default=0)
    title_line = (headings[0][0] if headings and headings[0][1] == top
                  and sum(1 for _, level in headings if level == top) == 1 else -1)
    table_body, table_header = _table_lines(lines, set(verbatim))
    paragraphs = _paragraphs(lines, set(verbatim) | table_body | table_header)

    numbers: list[Number] = []
    in_results = not has_headings
    sections: list[tuple[int, bool]] = []  # (heading level, results?) of the enclosing headings
    for i, line in enumerate(lines):
        heading = None if i in verbatim else _HEADING.match(line)
        if heading:
            level = len(heading.group(1))
            while sections and sections[-1][0] >= level:
                sections.pop()
            in_results = _heading_results(heading.group(2) or "", bool(sections and sections[-1][1]),
                                          title=i == title_line)
            sections.append((level, in_results))
        toks = tokens(line)
        if not toks:
            continue
        norm = _normalise(line)
        in_table = i in table_body
        caption = bool(_CAPTION.match(line))
        context_line = line.strip() if (in_table or heading or i in table_header) else None
        # Prose is read a paragraph at a time, so that a sentence wrapped
        # over several lines is one context and a cue word on the previous
        # line still counts.
        para, offset = paragraphs.get(i, (norm, 0))
        masks = [] if i in verbatim else [(m.start(), m.end(), reason)
                                           for reason, rx in _MASKS for m in rx.finditer(norm)]
        lead = _HEADING_NUMBER.match(line) if heading else _LIST_NUMBER.match(line)
        prev: Number | None = None
        prev_tok: Token | None = None
        for tok in toks:
            reason, role = "", VALUE
            before = norm[max(0, tok.start - 60):tok.start]  # the rules look at the words just before
            gap = norm[prev_tok.end:tok.start] if prev_tok else ""
            if tok.sign.startswith("±") or (prev_tok and gap.strip(" (") == "±"):
                role = UNCERTAINTY
            if i in verbatim:
                reason = verbatim[i]
            else:
                reason = next((r for s, e, r in masks if s <= tok.start < e), "")
            if not reason and lead and tok.start == lead.start(1):
                reason = "a heading number" if heading else "a list number"
            if not reason and i in table_header:
                reason = "a table header"
            if not reason:
                reason = _word_reason(tok, before, norm[tok.end:])
            # Ranges and lists continue what they started: "Sections 3-4",
            # "2019-2021", "seeds 1 to 3", "Tables 1 and 2".
            is_range = bool(prev and role == VALUE and not tok.sign and
                            gap.strip() in _RANGE_GAPS and prev.role == VALUE)
            if (prev and not reason and prev.reason in _CONTINUED and _is_whole(tok)
                    and gap.strip(" ,") in _RANGE_GAPS | {"", "and", "&", "or"}):
                reason = prev.reason
            decimals = "." in tok.body or bool(tok.exp)
            if not reason and not (decimals or tok.percent or role == UNCERTAINTY or in_table or caption or in_results):
                reason = "a whole number outside the results sections"
            cue = _cue(para, offset + tok.start, offset + tok.end) if not reason else ""
            value = tok.decimal()
            num = Number(
                text=line[tok.body_start if tok.sign.startswith("±") else tok.start:tok.end],
                value=value, exponent=value.as_tuple().exponent, line=i + 1, col=tok.start + 1,
                context=context_line if context_line is not None else _sentence(para, offset + tok.start),
                percent=tok.percent, role=role, result_like=not reason, reason=reason, cue=cue, in_table=in_table,
                relation=_relation(before) if role == VALUE else "")
            if is_range:
                numbers[-1] = _with(numbers[-1], role=RANGE_LOW)
                num = _with(num, role=RANGE_HIGH)
                if num.percent and not numbers[-1].percent:
                    numbers[-1] = _with(numbers[-1], percent=True)
            numbers.append(num)
            prev, prev_tok = num, tok
    return numbers


def _word_reason(tok: Token, before: str, after: str) -> str:
    """Why a literal is context, judged from the words around it: a
    reference, version, year, setting, count or confidence level; empty
    when none applies."""
    if _REFERENCE.search(before):
        return "a reference to a section, figure, table or equation"
    if _VERSION.search(before):
        return "a version number"
    if _is_year(tok):
        return "looks like a year"
    if _SETTING.search(before):
        return "a setting or sample size, not a result"
    if _is_whole(tok) and _COUNT.match(after):
        return "a count (seeds, runs, samples, ...)"
    if _is_confidence_level(tok) and _CONFIDENCE.match(after):
        return "a confidence level"
    return ""


def _paragraphs(lines: list[str], skip: set[int]) -> dict[int, tuple[str, int]]:
    """For each prose line: its paragraph (lines joined by spaces, sign
    spellings unified) and where the line starts in it.  Paragraphs end at
    blank lines, headings, skipped lines and list items."""
    out: dict[int, tuple[str, int]] = {}
    group: list[int] = []

    def close():
        text = " ".join(_normalise(lines[k]) for k in group)
        at = 0
        for k in group:
            out[k] = (text, at)
            at += len(lines[k]) + 1
        group.clear()

    for i, line in enumerate(lines):
        if i in skip or not line.strip() or _HEADING.match(line):
            close()
            continue
        if group and re.match(r"^\s*(?:[-*+]|\d{1,9}[.)])\s", line):
            close()
        group.append(i)
    close()
    return out


def _cue(norm: str, start: int, end: int) -> str:
    """The comparison word next to a literal ("improves", "over", "points"),
    looked for in the same sentence; empty when there is none."""
    starts = _sentence_starts(norm)
    m = _CUE_BEFORE.search(norm, starts[bisect.bisect_right(starts, start) - 1], start)
    if m:
        return (m.group("word") or m.group("delta")).lower()
    m = _CUE_AFTER.search(norm[end:])
    if m:
        return (m.group("unit") or m.group("word")).lower()
    return ""


def _with(n: Number, **changes) -> Number:
    d = dict(n.__dict__)
    d.update(changes)
    return Number(**d)


# --- LaTeX -----------------------------------------------------------------
#
# The LaTeX reader turns the document body into plain text and keeps, for
# every character of that text, its offset in the .tex file, so that lines,
# columns and the literal as written always point at the source.  Line ends
# are kept one for one, so line n of the text is line n of the file.  The
# plain text is then read with the same tokens and word rules as Markdown.

_TEX_LEVELS = {"part": 0, "chapter": 1, "section": 2, "subsection": 3, "subsubsection": 4, "paragraph": 5,
               "subparagraph": 6}
_TEX_SYMBOLS = {
    "pm": "±", "times": "×", "cdot": "·", "le": "≤", "leq": "≤", "leqslant": "≤", "ge": "≥", "geq": "≥",
    "geqslant": "≥", "lt": "<", "gt": ">", "approx": "≈", "simeq": "≈", "sim": "∼", "neq": "≠", "ne": "≠",
    "ldots": "…", "dots": "…", "cdots": "…", "dotsc": "…", "dotsb": "…", "textellipsis": "…",
    "textendash": "–", "textemdash": "—", "percent": "%", "textpercent": "%", "S": "§", "ell": "ℓ",
    "infty": "∞", "to": "→", "textasciitilde": "~", "mp": " ", "quad": " ", "qquad": " ", "enspace": " ",
    "thinspace": " ", "nobreakspace": " ", "newline": " ", "par": " ", "linebreak": " ",
}
_GREEK = {name: chr(code) for name, code in (
    ("alpha", 0x3B1), ("beta", 0x3B2), ("gamma", 0x3B3), ("delta", 0x3B4), ("epsilon", 0x3B5),
    ("varepsilon", 0x3B5), ("zeta", 0x3B6), ("eta", 0x3B7), ("theta", 0x3B8), ("vartheta", 0x3D1),
    ("iota", 0x3B9), ("kappa", 0x3BA), ("lambda", 0x3BB), ("mu", 0x3BC), ("nu", 0x3BD), ("xi", 0x3BE),
    ("pi", 0x3C0), ("rho", 0x3C1), ("sigma", 0x3C3), ("tau", 0x3C4), ("upsilon", 0x3C5), ("phi", 0x3C6),
    ("varphi", 0x3C6), ("chi", 0x3C7), ("psi", 0x3C8), ("omega", 0x3C9), ("Gamma", 0x393), ("Delta", 0x394),
    ("Theta", 0x398), ("Lambda", 0x39B), ("Xi", 0x39E), ("Pi", 0x3A0), ("Sigma", 0x3A3), ("Phi", 0x3A6),
    ("Psi", 0x3A8), ("Omega", 0x3A9))}
_TEX_FUNCTIONS = {"log", "ln", "lg", "exp", "sin", "cos", "tan", "max", "min", "sup", "inf", "lim", "liminf",
                  "limsup", "det", "Pr", "gcd", "dim", "ker", "bmod", "pmod"}
_TEX_REFERENCE = {"ref", "eqref", "cref", "Cref", "autoref", "Autoref", "pageref", "nameref", "vref", "Vref",
                  "crefrange", "Crefrange", "labelcref", "cpageref", "Cpageref", "hyperlink",
                  "hypertarget"}
_TEX_CITE = re.compile(r"^(?:[A-Za-z]*cite[A-Za-z]*|nocite|bibitem)$")
# Commands whose arguments are file names or addresses, with their arguments.
_TEX_PATHS = {"input": "m", "include": "m", "url": "m", "nolinkurl": "m",
              "bibliography": "m", "addbibresource": "om", "includepdf": "om", "lstinputlisting": "om",
              "inputminted": "omm", "graphicspath": "m", "includeonly": "m", "href": "m"}
# Commands left out with their arguments: layout, definitions, settings.
_TEX_DROP = {
    "vspace": "sm", "hspace": "sm", "addvspace": "m", "setlength": "mm", "addtolength": "mm", "setcounter": "mm",
    "addtocounter": "mm", "stepcounter": "m", "refstepcounter": "m", "rule": "omm", "color": "om",
    "pagecolor": "om", "hypersetup": "m", "pagestyle": "m", "thispagestyle": "m", "linespread": "m",
    "fontsize": "mm", "enlargethispage": "sm", "captionsetup": "om", "setlist": "om", "newcommand": "smoom",
    "renewcommand": "smoom", "providecommand": "smoom", "DeclareRobustCommand": "smoom",
    "newtheorem": "smomo", "newenvironment": "smoomm", "renewenvironment": "smoomm",
    "DeclareMathOperator": "smm", "newcounter": "mo", "usepackage": "om", "RequirePackage": "om",
    "documentclass": "om", "bibliographystyle": "m", "theoremstyle": "m", "crefname": "mmm", "Crefname": "mmm",
    "phantom": "m", "hphantom": "m", "vphantom": "m", "setcitestyle": "m", "numberwithin": "omm",
    "newlength": "m", "settowidth": "mm", "sisetup": "m", "tikzset": "m", "pgfplotsset": "m",
    "usetikzlibrary": "m", "definecolor": "mmm", "cline": "m", "cmidrule": "opm", "specialrule": "mmm",
    "hhline": "m", "addlinespace": "o", "label": "m", "includegraphics": "som",
}
# Commands whose last argument is text and whose other arguments are not.
_TEX_TEXT_LAST = {"textcolor": "om", "colorbox": "om", "fcolorbox": "omm", "multicolumn": "mm",
                  "multirow": "omomo", "resizebox": "smm", "scalebox": "mo", "rotatebox": "om", "raisebox": "moo",
                  "parbox": "ooom", "makebox": "oo", "framebox": "oo", "footnote": "o", "footnotetext": "o",
                  "hyperref": "o", "operatorname": "s", "smash": "o"}
_TEX_FRACTIONS = {"frac": "mm", "tfrac": "mm", "dfrac": "mm", "cfrac": "omm", "binom": "mm", "tbinom": "mm",
                  "dbinom": "mm", "sqrt": "om", "nicefrac": "omm", "sfrac": "omm"}
_TEX_RULES = {"hline", "toprule", "midrule", "bottomrule", "cline", "cmidrule", "specialrule", "hhline"}
_TEX_VERBATIM = {"verbatim", "Verbatim", "BVerbatim", "lstlisting", "minted", "alltt", "spverbatim", "comment",
                 "filecontents"}
_TEX_DRAWINGS = {"tikzpicture", "pgfpicture", "picture", "axis", "semilogyaxis", "semilogxaxis", "loglogaxis",
                 "pspicture", "tikzcd"}
_TEX_MATH = {"equation", "align", "gather", "multline", "eqnarray", "displaymath", "math", "flalign", "alignat",
             "dmath", "dgroup"}
_TEX_TABLES = {"tabular": "om", "tabular*": "mom", "tabularx": "mom", "tabulary": "mom", "longtable": "om",
               "longtable*": "om", "array": "om", "tblr": "om", "xltabular": "mom", "supertabular": "om"}
_TEX_ENV_ARGS = {"minipage": "ooom", "multicols": "m", "multicols*": "m", "wrapfigure": "oomm",
                 "wraptable": "oomm", "subfigure": "om", "thebibliography": "m", "alignat": "m",
                 "alignat*": "m", "minted": "om", "lstlisting": "o", "Verbatim": "o", "BVerbatim": "o",
                 "list": "mm", "adjustbox": "m", "tcolorbox": "o", "spacing": "m"}

_UNIT_PERCENT = re.compile(r"\\percent(?![A-Za-z])|%")
_DOCUMENT = re.compile(r"\\begin\s*\{document\}")
_END_DOCUMENT = re.compile(r"\\end\s*\{document\}")
_ALIAS = re.compile(r"\\(?:(?:re|provide)?newcommand\*?\s*\{?\s*\\([A-Za-z]+)\s*\}?|def\s*\\([A-Za-z]+))"
                    r"\s*\{\s*\\([A-Za-z]+)\s*\}")


def _commented(s: str, pos: int) -> bool:
    """True when `pos` is inside a % comment of its line."""
    k = max(s.rfind("\n", 0, pos), s.rfind("\r", 0, pos)) + 1
    while k < pos:
        if s[k] == "\\":
            k += 2
            continue
        if s[k] == "%":
            return True
        k += 1
    return False


class _Table:
    """Where a tabular is in the plain text, its row ends and its rules."""

    def __init__(self, start: int):
        self.start = start
        self.end = start
        self.row_ends: list[int] = []
        self.rules: list[int] = []
        self.rows: list[tuple[int, int]] = []
        self.header_end = -1

    def finish(self, out: list[str]) -> None:
        """Split into rows; the header is the rows above the first rule
        with rows both above and below it (``\\midrule``, ``\\hline``)."""
        bounds = [self.start] + [e for e in self.row_ends if self.start <= e <= self.end] + [self.end]
        self.rows = [(a, b) for a, b in zip(bounds, bounds[1:])
                     if any(not c.isspace() and c != "|" for c in out[a:b])]
        for r in sorted(self.rules):
            if any(b <= r for _, b in self.rows) and any(a >= r for a, _ in self.rows):
                self.header_end = r
                break


@dataclass(frozen=True)
class _TexCtx:
    math: bool = False
    table: _Table | None = None


class _TexReader:
    """One pass over a LaTeX document: its plain text, the source offset of
    every character of it, and the spans the classification needs (context
    regions, math, tables, captions, headings, the abstract)."""

    def __init__(self, s: str):
        self.s = s
        self.out: list[str] = []
        self.src: list[int] = []
        self.regions: list[tuple[int, int, str]] = []
        self.math: list[tuple[int, int]] = []
        self.captions: list[tuple[int, int]] = []
        self.tables: list[_Table] = []
        self.headings: list[tuple[int, int, int]] = []  # (start, end, level)
        self.abstracts: list[tuple[int, int]] = []
        self.greek = dict(_GREEK)

    # Output.

    def emit(self, text: str, at: int) -> None:
        for ch in text:
            self.out.append(ch)
            self.src.append(at)

    def newline(self, i: int) -> int:
        self.emit("\n", i)
        return i + 2 if self.s.startswith("\r\n", i) else i + 1

    def drop(self, i: int, j: int) -> None:
        """Leave s[i:j] out of the text, keeping its line ends."""
        k = i
        while k < j:
            if self.s[k] in "\r\n":
                k = self.newline(k)
            else:
                k += 1

    def raw(self, i: int, j: int, reason: str) -> None:
        """Copy s[i:j] as it is, marked as context for `reason`."""
        start = len(self.out)
        k = i
        while k < j:
            if self.s[k] in "\r\n":
                k = self.newline(k)
            else:
                self.emit(self.s[k], k)
                k += 1
        self.regions.append((start, len(self.out), reason))

    # Reading the source.

    def line_end(self, i: int, end: int) -> int:
        while i < end and self.s[i] not in "\r\n":
            i += 1
        return i

    def brace_end(self, i: int, end: int) -> int:
        """Index of the brace closing the one at `i` (or `end`)."""
        s, depth, k = self.s, 0, i
        while k < end:
            c = s[k]
            if c == "\\":
                k += 2
                continue
            if c == "%":
                k = self.line_end(k, end)
                continue
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    return k
            k += 1
        return end

    def bracket_end(self, i: int, end: int, close: str = "]") -> int:
        s, depth, k = self.s, 0, i + 1
        while k < end:
            c = s[k]
            if c == "\\":
                k += 2
                continue
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
            elif c == close and depth <= 0:
                return k
            k += 1
        return end

    def skip_space(self, i: int, end: int) -> int:
        """Past spaces and at most one line end (an argument may follow a
        line break, but not a blank line)."""
        s = self.s
        while i < end and s[i] in " \t":
            i += 1
        if i < end and s[i] in "\r\n":
            k = i + (2 if s.startswith("\r\n", i) else 1)
            while k < end and s[k] in " \t":
                k += 1
            if k < end and s[k] not in "\r\n":
                return k
        return i

    def name_end(self, j: int, end: int) -> int:
        k = j
        while k < end and self.s[k].isascii() and self.s[k].isalpha():
            k += 1
        return k if k > j else min(j + 1, end)

    def arg(self, i: int, end: int, kind: str):
        """(content start, content end, next index) of one argument, or
        None when it is absent.  Kinds: m (a group, a command or one
        character), o ([...]), p ((...)), s (a star)."""
        s = self.s
        j = self.skip_space(i, end)
        if j >= end:
            return None
        if kind == "s":
            return (j, j + 1, j + 1) if s[j] == "*" else None
        if kind in "op":
            opening, close = ("[", "]") if kind == "o" else ("(", ")")
            if s[j] != opening:
                return None
            k = self.bracket_end(j, end, close)
            return j + 1, k, min(k + 1, end)
        if s[j] == "{":
            k = self.brace_end(j, end)
            return j + 1, k, min(k + 1, end)
        if s[j] == "\\":
            k = self.name_end(j + 1, end)
            return j, k, k
        if s[j] in "}]%":
            return None
        return j, j + 1, j + 1

    def args(self, i: int, end: int, spec: str):
        """The arguments of `spec` in order (None for absent ones) and the
        index after the last one read."""
        found = []
        for kind in spec:
            a = self.arg(i, end, kind)
            found.append(a)
            if a:
                i = a[2]
        return found, i

    def apply(self, i: int, end: int, spec: str, actions, ctx: _TexCtx) -> int:
        """Read the arguments of `spec`; for each one present run its
        action: "drop", "run" (read as text), or a reason (copied as
        context for that reason)."""
        found, nxt = self.args(i, end, spec)
        pos = i
        for a, action in zip(found, actions):
            if not a:
                continue
            cs, ce, _ = a
            self.drop(pos, cs)
            if action == "drop":
                self.drop(cs, ce)
            elif action == "run":
                self.run(cs, ce, ctx)
            else:
                self.raw(cs, ce, action)
            pos = ce
        self.drop(pos, nxt)
        return nxt

    def env_end(self, name: str, i: int, end: int) -> tuple[int, int]:
        """(start, end) of the \\end{name} closing the environment whose
        body starts at `i`; (end, end) when it is missing."""
        rx = re.compile(r"\\(begin|end)\s*\{" + re.escape(name) + r"\}")
        depth = 1
        for m in rx.finditer(self.s, i, end):
            if _commented(self.s, m.start()):
                continue
            depth += 1 if m.group(1) == "begin" else -1
            if depth == 0 or (name.rstrip("*") in _TEX_VERBATIM and m.group(1) == "end"):
                return m.start(), m.end()
        return end, end

    def prev_digit(self) -> bool:
        return bool(self.out) and self.out[-1].isdigit()

    def group_follows(self, j: int) -> bool:
        """A thousands group follows at `j`: exactly three digits."""
        s = self.s
        return j + 3 <= len(s) and s[j:j + 3].isdigit() and (j + 3 == len(s) or not s[j + 3].isdigit())

    # The document.

    def read(self) -> None:
        s = self.s
        begin = next((m for m in _DOCUMENT.finditer(s) if not _commented(s, m.start())), None)
        start, end = (1 if s.startswith("\ufeff") else 0), len(s)
        if begin:
            for m in _ALIAS.finditer(s, 0, begin.start()):
                char = _GREEK.get(m.group(3)) or _TEX_SYMBOLS.get(m.group(3), "").strip()
                if char and not _commented(s, m.start()):
                    self.greek[m.group(1) or m.group(2)] = char
            self.drop(0, begin.end())
            start = begin.end()
            stop = next((m for m in _END_DOCUMENT.finditer(s, start) if not _commented(s, m.start())), None)
            if stop:
                end = stop.start()
        self.run(start, end, _TexCtx())
        self.drop(end, len(s))

    def run(self, i: int, end: int, ctx: _TexCtx) -> None:
        s = self.s
        while i < end:
            c = s[i]
            if c in "\r\n":
                i = self.newline(i)
            elif c == "%":
                i = self.line_end(i, end)
            elif c == "\\":
                i = self.command(i, end, ctx)
            elif c == "{":
                if s.startswith("{,}", i) and self.prev_digit():
                    self.emit(",", i + 1)
                    i += 3
                    continue
                k = self.brace_end(i, end)
                self.run(i + 1, k, ctx)
                i = min(k + 1, end)
            elif c == "}":
                i += 1
            elif c == "$":
                if ctx.math:
                    i += 1
                    continue
                double = s.startswith("$$", i)
                start = i + (2 if double else 1)
                close = self.math_close(start, end, "$$" if double else "$")
                self.math_span(start, close, ctx)
                i = min(close + (2 if double else 1), end)
            elif ctx.math and c in "^_":
                i = self.index(i, end, ctx)
            elif c == "&":
                self.emit("|" if ctx.table and not ctx.math else " ", i)
                i += 1
            elif c == "~":
                self.emit("," if self.prev_digit() and self.group_follows(i + 1) else " ", i)
                i += 1
            elif not ctx.math and s.startswith("--", i):
                dashes = 3 if s.startswith("---", i) else 2
                self.emit("—" if dashes == 3 else "–", i)
                i += dashes
            elif not ctx.math and c == "`":
                double = s.startswith("``", i)
                self.emit("“" if double else "‘", i)
                i += 2 if double else 1
            elif not ctx.math and s.startswith("''", i):
                self.emit("”", i)
                i += 2
            elif (ctx.math and c == "," and self.prev_digit() and i + 1 < end and s[i + 1].isdigit()
                  and not self.group_follows(i + 1)):
                self.emit(", ", i)  # a list in a formula, {3,5,7}; thousands are 1{,}304
                i += 1
            else:
                if ctx.math and c.isalpha() and self.prev_digit():
                    self.emit(" ", i)  # 0.207m is 0.207 times m
                self.emit(c, i)
                i += 1

    def math_close(self, i: int, end: int, delim: str) -> int:
        s, k = self.s, i
        while k < end:
            if s.startswith(delim, k):
                return k
            if s[k] == "\\":
                k += 2
                continue
            if s[k] == "%":
                k = self.line_end(k, end)
                continue
            k += 1
        return end

    def math_span(self, i: int, end: int, ctx: _TexCtx) -> None:
        start = len(self.out)
        self.run(i, end, _TexCtx(math=True, table=ctx.table))
        self.math.append((start, len(self.out)))

    def index(self, i: int, end: int, ctx: _TexCtx) -> int:
        """A sub- or superscript, written ^{...} in the text: context."""
        s = self.s
        start = len(self.out)
        self.emit(s[i], i)
        j = i + 1
        while j < end and s[j] in " \t":
            j += 1
        if j >= end:
            return end
        if s[j] == "{":
            k = self.brace_end(j, end)
            self.emit("{", j)
            self.run(j + 1, k, ctx)
            self.emit("}", min(k, end - 1))
            nxt = min(k + 1, end)
        elif s[j] == "\\":
            self.emit("{", j)
            nxt = self.command(j, end, ctx)
            self.emit("}", nxt - 1)
        else:
            self.emit("{" + s[j] + "}", j)
            nxt = j + 1
        self.regions.append((start, len(self.out), "a math index"))
        return nxt

    def command(self, i: int, end: int, ctx: _TexCtx) -> int:
        s = self.s
        j = i + 1
        if j >= end:
            return end
        if not (s[j].isascii() and s[j].isalpha()):
            return self.symbol(i, end, ctx)
        k = self.name_end(j, end)
        name = s[j:k]
        if name == "begin":
            return self.environment(i, k, end, ctx)
        if name == "end":
            self.drop(i, k)
            return self.apply(k, end, "m", ["drop"], ctx)
        if name in _TEX_LEVELS:
            found, _ = self.args(k, end, "som")
            self.drop(i, k)
            nxt = self.apply(k, end, "so", ["drop", "drop"], ctx)
            start = len(self.out)
            nxt = self.apply(nxt, end, "m", ["run"], ctx)
            if found[2]:
                self.headings.append((start, len(self.out), _TEX_LEVELS[name]))
            return nxt
        if name in _TEX_SYMBOLS:
            self.emit(_TEX_SYMBOLS[name], i)
            return k
        if name in self.greek:
            self.emit(self.greek[name], i)
            return k
        if name in _TEX_FUNCTIONS:
            self.emit(" " + name, i)
            return k
        if name in _TEX_REFERENCE or _TEX_CITE.match(name):
            _, nxt = self.args(k, end, "soom")
            self.raw(i, nxt, "a reference to a section, figure, table or equation" if name in _TEX_REFERENCE
                     else "a citation")
            return nxt
        if name in _TEX_PATHS:
            _, nxt = self.args(k, end, _TEX_PATHS[name])
            self.raw(i, nxt, "a link or file path")
            return nxt
        if name in _TEX_RULES and ctx.table and not ctx.math:
            ctx.table.rules.append(len(self.out))
        if name in _TEX_DROP:
            spec = _TEX_DROP[name]
            self.drop(i, k)
            return self.apply(k, end, spec, ["drop"] * len(spec), ctx)
        if name in ("verb", "lstinline", "mintinline"):
            return self.inline_code(i, k, end)
        if name in ("caption", "captionof", "subcaption"):
            spec = "smo" if name == "captionof" else "so"
            self.drop(i, k)
            nxt = self.apply(k, end, spec, ["drop"] * len(spec), ctx)
            start = len(self.out)
            nxt = self.apply(nxt, end, "m", ["run"], ctx)
            self.captions.append((start, len(self.out)))
            return nxt
        if name == "item":
            self.emit(" ", i)
            return self.apply(k, end, "o", ["a list number"], ctx)
        if name in _TEX_FRACTIONS:
            return self.fraction(k, end, name, ctx)
        if name in ("num", "SI", "qty", "SIrange", "numrange", "qtyrange", "ang"):
            return self.siunitx(k, end, name, ctx)
        if name == "texorpdfstring":
            return self.apply(k, end, "mm", ["run", "drop"], ctx)
        if name in _TEX_TEXT_LAST:
            spec = _TEX_TEXT_LAST[name]
            self.emit(" ", i)
            nxt = self.apply(k, end, spec, ["drop"] * len(spec), ctx)
            return self.apply(nxt, end, "m", ["run"], ctx)
        if len(name) == 1 and name in "cvuHdbtkr" and k < end and s[k] == "{":
            return k  # an accent: \v{s}
        self.emit(" ", i)
        return k

    def symbol(self, i: int, end: int, ctx: _TexCtx) -> int:
        """A command named by one character that is not a letter."""
        s = self.s
        j = i + 1
        c = s[j]
        if c == "\\":
            if ctx.table and not ctx.math:
                ctx.table.row_ends.append(len(self.out))
            self.emit(" ", i)
            return self.apply(j + 1, end, "so", ["drop", "drop"], ctx)
        if c == "%":
            self.emit("%", j)
        elif c == ",":
            self.emit("," if self.prev_digit() and self.group_follows(j + 1) else " ", i)
        elif c in ";:! \t":
            self.emit(" ", i)
        elif c in "\r\n":
            self.emit(" ", i)
            return j
        elif c in "$&#_{}":
            self.emit(c, j)
        elif c in "([":
            close = self.math_close(j + 1, end, "\\)" if c == "(" else "\\]")
            self.math_span(j + 1, close, ctx)
            return min(close + 2, end)
        elif c in "'\"^~`=.-/@)]|":
            pass  # accents, discretionary hyphens, stray closers
        else:
            self.emit(c, j)
        return j + 1

    def environment(self, i: int, k: int, end: int, ctx: _TexCtx) -> int:
        """\\begin{name} at `i` (its argument read from `k`) to \\end{name}."""
        a = self.arg(k, end, "m")
        if not a:
            self.drop(i, k)
            return k
        name = self.s[a[0]:a[1]].strip()
        base = name.rstrip("*")
        body = a[2]
        close, after = self.env_end(name, body, end)
        self.drop(i, body)
        spec = _TEX_TABLES.get(name) or _TEX_ENV_ARGS.get(name) or "o"
        if base in ("comment", "filecontents"):
            self.drop(body, close)
        elif base in _TEX_VERBATIM:
            body = self.apply(body, close, spec, ["drop"] * len(spec), ctx)
            self.raw(body, close, "inside a code block")
        elif base in _TEX_DRAWINGS:
            self.raw(body, close, "inside a drawing")
        elif base == "thebibliography":
            self.raw(body, close, "a citation")
        elif name in _TEX_TABLES:
            body = self.apply(body, close, spec, ["drop"] * len(spec), ctx)
            table = _Table(len(self.out))
            self.run(body, close, _TexCtx(math=ctx.math, table=table))
            table.end = len(self.out)
            table.finish(self.out)
            self.tables.append(table)
        elif base in _TEX_MATH:
            body = self.apply(body, close, spec, ["drop"] * len(spec), ctx)
            self.math_span(body, close, ctx)
        else:
            body = self.apply(body, close, spec, ["drop"] * len(spec), ctx)
            start = len(self.out)
            self.run(body, close, ctx)
            if base == "abstract":
                self.abstracts.append((start, len(self.out)))
        self.drop(close, after)
        return after

    def inline_code(self, i: int, k: int, end: int) -> int:
        """\\verb|...|, \\lstinline{...}: copied as code."""
        s = self.s
        j = k + 1 if k < end and s[k] == "*" else k
        if j < end and s[j] == "[":
            j = self.bracket_end(j, end) + 1
        if j >= end:
            self.raw(i, end, "inside a code block")
            return end
        if s[j] == "{":
            close = self.brace_end(j, end)
        else:
            stop = self.line_end(j, end)
            close = s.find(s[j], j + 1, stop)
            close = stop if close < 0 else close
        nxt = min(close + 1, end)
        self.raw(i, nxt, "inside a code block")
        return nxt

    def fraction(self, k: int, end: int, name: str, ctx: _TexCtx) -> int:
        """\\frac{a}{b}, \\tfrac12, \\sqrt{2}: read as (a)/(b), context."""
        spec = _TEX_FRACTIONS[name]
        found, nxt = self.args(k, end, spec)
        start = len(self.out)
        pos = k
        for n, a in enumerate(a for kind, a in zip(spec, found) if kind == "m" and a):
            cs, ce, _ = a
            self.drop(pos, cs)
            self.emit("/(" if n else "(", cs)
            self.run(cs, ce, ctx)
            self.emit(")", max(cs, ce - 1))
            pos = ce
        self.drop(pos, nxt)
        self.regions.append((start, len(self.out), "part of a formula"))
        return nxt

    def siunitx(self, k: int, end: int, name: str, ctx: _TexCtx) -> int:
        """\\num{1.2e-3}, \\SI{94.2}{\\percent}, \\qty{3}{\\ms}, \\SIrange{1}{2}{\\s}."""
        values = 2 if name.endswith("range") else 1
        unit = name in ("SI", "qty", "SIrange", "qtyrange")
        found, nxt = self.args(k, end, "o" + "m" * (values + unit))
        pos = k
        if found[0]:
            self.drop(pos, found[0][2])
            pos = found[0][2]
        for n, a in enumerate(found[1:1 + values]):
            if not a:
                continue
            self.drop(pos, a[0])
            if n:
                self.emit("–", a[0])
            self.run(a[0], a[1], ctx)
            pos = a[1]
        u = found[-1] if unit else None
        if u:
            # The % of \SI{94.2}{\percent} points at the value's last
            # character, so that the literal as written is 94.2.
            self.drop(pos, u[0])
            self.emit("%" if _UNIT_PERCENT.search(self.s, u[0], u[1]) else " ", self.src[-1] if self.src else u[0])
            pos = u[1]
        self.drop(pos, nxt)
        return nxt


def _collapse(text: str) -> str:
    return " ".join(text.split())


def extract_latex(text: str) -> list[Number]:
    """Every numeric literal in a LaTeX report, in reading order, with its
    position in the .tex file, its precision as written and its
    classification.

    The preamble, comments and comment environments are left out.  Numbers
    in verbatim and listings, drawings, the bibliography, citations, labels
    and references, file names, sub- and superscripts, fractions and roots,
    and the coefficients and whole-number powers of a formula are context.
    Sectioning commands and the abstract play the part of Markdown
    headings; tabular rows are table rows (the rows above the first rule
    are the header); captions are captions.
    """
    reader = _TexReader(text)
    reader.read()
    out, src = reader.out, reader.src
    clean = "".join(out)
    clines = clean.split("\n")
    starts = [0] + [m.end() for m in _LINE_END.finditer(text)]
    cstarts = [0]
    for line in clines[:-1]:
        cstarts.append(cstarts[-1] + len(line) + 1)

    regions = sorted(reader.regions)
    tables = sorted(reader.tables, key=lambda t: t.start)
    table_lines: set[int] = set()
    for t in tables:
        for a, b in t.rows:
            first = bisect.bisect_right(cstarts, a) - 1
            last = bisect.bisect_right(cstarts, max(a, b - 1)) - 1
            table_lines.update(range(first, last + 1))

    # Paragraphs of the plain text, for sentence contexts and cue words.
    paragraphs: dict[int, tuple[str, int]] = {}
    group: list[int] = []

    def close():
        joined = " ".join(_normalise(clines[g]) for g in group)
        at = 0
        for g in group:
            paragraphs[g] = (joined, at)
            at += len(clines[g]) + 1
        group.clear()

    def line_of(pos):
        return bisect.bisect_right(cstarts, pos) - 1

    heading_starts = {line_of(a) for a, _, _ in reader.headings}
    # A heading ends its paragraph unless text follows it on its line.
    heading_ends = {line_of(max(a, b - 1)) for a, b, _ in reader.headings
                    if not clean[b:cstarts[line_of(max(a, b - 1))] + len(clines[line_of(max(a, b - 1))])].strip()}
    for n, line in enumerate(clines):
        if n in heading_starts:
            close()
        if n in table_lines or not line.strip():
            close()
            continue
        group.append(n)
        if n in heading_ends:
            close()
    close()

    # Section changes in text order: (position, kind, level, end); kind 0
    # is the abstract, 1 a sectioning command.
    events = sorted([(a, 1, level, b) for a, b, level in reader.headings]
                    + [(a, 0, 2, b) for a, b in reader.abstracts])

    def inside(spans, p):
        return any(a <= p < b for a, b in spans)

    def math_at(p):
        """The innermost formula around position `p`, if any."""
        spans = [(a, b) for a, b in reader.math if a <= p < b]
        return min(spans, key=lambda ab: ab[1] - ab[0]) if spans else None

    def region_at(p):
        best = None
        for a, b, reason in regions:
            if a > p:
                break
            if p < b and (best is None or a >= best[0]):
                best = (a, reason)
        return best[1] if best else ""

    numbers: list[Number] = []
    in_results = not reader.headings
    sections: list[tuple[int, bool]] = []
    saved: list[tuple[list, bool, int]] = []  # the state outside an abstract, and where the abstract ends
    ev = 0
    for i, line in enumerate(clines):
        toks = tokens(line)
        if not toks:
            continue
        norm = _normalise(line)
        para, offset = paragraphs.get(i, (norm, 0))
        masks = [(m.start(), m.end(), reason) for reason, rx in _MASKS for m in rx.finditer(norm)]
        prev: Number | None = None
        prev_tok: Token | None = None
        for tok in toks:
            p = cstarts[i] + tok.start
            while saved and p >= saved[-1][2]:
                sections, in_results, _ = saved.pop()
            while ev < len(events) and events[ev][0] <= p:
                pos, kind, level, stop = events[ev]
                ev += 1
                if kind == 0:
                    saved.append((list(sections), in_results, stop))
                    sections, in_results = [(level, True)], True
                    continue
                while sections and sections[-1][0] >= level:
                    sections.pop()
                in_results = _heading_results(_collapse(clean[pos:stop]), bool(sections and sections[-1][1]),
                                              title=False)
                sections.append((level, in_results))
            reason, role = "", VALUE
            before = norm[max(0, tok.start - 60):tok.start]
            gap = norm[prev_tok.end:tok.start] if prev_tok else ""
            if tok.sign.startswith("±") or (prev_tok and gap.strip(" (") == "±"):
                role = UNCERTAINTY
            span = math_at(p)
            # The Markdown masks (paths, dates, ...) read prose: in a formula
            # M/2 is a quotient, not a path.
            reason = region_at(p) or ("" if span else next((r for s, e, r in masks if s <= tok.start < e), ""))
            table = next((t for t in reversed(tables) if t.start <= p < t.end), None)
            row = next(((a, b) for a, b in table.rows if a <= p < b), None) if table else None
            if not reason and table and p < table.header_end:
                reason = "a table header"
            if not reason:
                reason = _word_reason(tok, before, norm[tok.end:])
            if span and _is_whole(tok) and not reason:
                # A whole number in a formula is part of it ((0,1), 2\ell+1,
                # m=56), unless the formula is the number alone ($390$).
                if norm[tok.end:].lstrip(" ").startswith("^"):
                    reason = "a power in a formula"
                elif _collapse(clean[span[0]:span[1]]) != _collapse(clean[p:cstarts[i] + tok.end]):
                    reason = "part of a formula"
            is_range = bool(prev and role == VALUE and not tok.sign and
                            gap.strip() in _RANGE_GAPS and prev.role == VALUE)
            if (prev and not reason and prev.reason in _CONTINUED and _is_whole(tok)
                    and gap.strip(" ,") in _RANGE_GAPS | {"", "and", "&", "or"}):
                reason = prev.reason
            caption = inside(reader.captions, p)
            decimals = "." in tok.body or bool(tok.exp)
            if not reason and not (decimals or tok.percent or role == UNCERTAINTY or row or caption or in_results):
                reason = "a whole number outside the results sections"
            cue = _cue(para, offset + tok.start, offset + tok.end) if not reason else ""
            value = tok.decimal()
            first = cstarts[i] + (tok.body_start if tok.sign.startswith("±") else tok.start)
            a, b = src[first], src[cstarts[i] + tok.end - 1] + 1
            written = text[a:b] if b > a else line[first - cstarts[i]:tok.end]
            ln = bisect.bisect_right(starts, a)
            heading = next(((x, y) for x, y, _ in reader.headings if x <= p < y), None)
            if row:
                context = _collapse(clean[row[0]:row[1]]).strip(" |")
            elif heading:
                context = _collapse(clean[heading[0]:heading[1]])
            else:
                context = _collapse(_sentence(para, offset + tok.start))
            num = Number(
                text=written, value=value, exponent=value.as_tuple().exponent, line=ln,
                col=a - starts[ln - 1] + 1, context=context, percent=tok.percent, role=role,
                result_like=not reason, reason=reason, cue=cue, in_table=row is not None,
                relation=_relation(before) if role == VALUE else "")
            if is_range:
                numbers[-1] = _with(numbers[-1], role=RANGE_LOW)
                num = _with(num, role=RANGE_HIGH)
                if num.percent and not numbers[-1].percent:
                    numbers[-1] = _with(numbers[-1], percent=True)
            numbers.append(num)
            prev, prev_tok = num, tok
    return numbers


EXTRACTORS: dict[str, Callable[[str], list[Number]]] = {
    ".md": extract_markdown,
    ".markdown": extract_markdown,
    ".mdown": extract_markdown,
    ".txt": extract_markdown,
    ".tex": extract_latex,
    ".ltx": extract_latex,
    ".latex": extract_latex,
}


class ReportFormatError(ValueError):
    """The report cannot be read: unknown format or not UTF-8 text."""


def read_report(path: str | Path) -> str:
    """The text of a report file, decoded as UTF-8 (a byte-order mark is
    dropped).  Raises ReportFormatError when it is not UTF-8."""
    data = Path(path).read_bytes()
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        raise ReportFormatError(f"{path} is not UTF-8 text (byte {e.start}); save it as UTF-8 and scan again") from None


def extract_file(path: str | Path) -> list[Number]:
    """The numbers in the report at `path`, read by the extractor for its
    suffix.  Raises ReportFormatError for formats not read yet."""
    suffix = Path(path).suffix.lower()
    extractor = EXTRACTORS.get(suffix)
    if extractor is None:
        raise ReportFormatError(f"scan reads Markdown (.md) and LaTeX (.tex) reports; {Path(path).name} is "
                                "neither")
    return extractor(read_report(path))
