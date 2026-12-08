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

Only Markdown is read in v0.2a.  Other report formats plug in through
`EXTRACTORS` (one function from text to numbers per file suffix); LaTeX is
planned for v0.2b.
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
            if not reason and _REFERENCE.search(before):
                reason = "a reference to a section, figure, table or equation"
            if not reason and _VERSION.search(before):
                reason = "a version number"
            if not reason and _is_year(tok):
                reason = "looks like a year"
            if not reason and _SETTING.search(before):
                reason = "a setting or sample size, not a result"
            if not reason and _is_whole(tok) and _COUNT.match(norm[tok.end:]):
                reason = "a count (seeds, runs, samples, ...)"
            if not reason and _is_confidence_level(tok) and _CONFIDENCE.match(norm[tok.end:]):
                reason = "a confidence level"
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


EXTRACTORS: dict[str, Callable[[str], list[Number]]] = {
    ".md": extract_markdown,
    ".markdown": extract_markdown,
    ".mdown": extract_markdown,
    ".txt": extract_markdown,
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
        if suffix in (".tex", ".latex"):
            raise ReportFormatError("LaTeX reports are planned for v0.2b; scan reads Markdown (.md) in v0.2a")
        raise ReportFormatError(f"scan reads Markdown reports (.md); {Path(path).name} is not one")
    return extractor(read_report(path))
