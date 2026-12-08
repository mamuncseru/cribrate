"""Terminal output: wrapping, tables, and colour that only repeats what the
words already say."""

from __future__ import annotations

import os
import shutil
import sys
import textwrap

STYLES = {"good": "32", "bad": "31", "warn": "33", "dim": "2", "bold": "1"}
# The word shown for each state, and its style.
STATE = {"pass": ("PASS", "good"), "fail": ("FAIL", "bad"), "vacuous": ("COULD NOT FAIL", "bad"),
         "ask": ("ASK", "warn"), "pending": ("NOT RUN", "warn"), "out of date": ("OUT OF DATE", "warn"),
         "missing": ("MISSING", "bad"), "error": ("ERROR", "bad"),
         "open": ("OPEN", "warn"), "ready": ("READY TO SIGN", "warn"), "signed": ("SIGNED", "good")}

plain = False


def width() -> int:
    return max(50, min(shutil.get_terminal_size((88, 24)).columns, 100))


def colour() -> bool:
    return not plain and sys.stdout.isatty() and "NO_COLOR" not in os.environ and os.environ.get("TERM") != "dumb"


def style(text: str, name: str) -> str:
    return f"\033[{STYLES[name]}m{text}\033[0m" if colour() and name in STYLES else text


def state(s: str, pad: int = 0) -> str:
    word, name = STATE.get(s, (s.upper(), "bold"))
    return style(word.ljust(pad), name)


def wrap(text: str, indent: int = 0, label: str = "") -> str:
    """Wrap to the terminal; lines of `text` stay separate lines.  `label`
    is put in the indent of the first line."""
    pad, out = " " * indent, []
    for i, line in enumerate(str(text).split("\n")):
        lines = textwrap.wrap(line, width() - indent, break_long_words=False, break_on_hyphens=False) or [""]
        out += [pad + l for l in lines]
    if label and out:
        out[0] = label.ljust(indent)[:indent] + out[0][indent:]
    return "\n".join(out)


def table(headers: list[str], rows: list[list[str]], styles: dict[int, callable] | None = None) -> str:
    """An aligned table.  `styles[i]` colours column i after padding."""
    cols = [max(len(str(r[i])) for r in [headers] + rows) for i in range(len(headers))]
    out = [style("  ".join(h.ljust(w) for h, w in zip(headers, cols)).rstrip(), "dim")]
    for r in rows:
        cells = []
        for i, (v, w) in enumerate(zip(r, cols)):
            cell = str(v).ljust(w)
            cells.append(styles[i](cell) if styles and i in styles else cell)
        out.append("  ".join(cells).rstrip())
    return "\n".join(out)


def rule(left: str, right: str = "") -> str:
    fill = max(3, width() - len(left) - len(right) - 6)
    return style(f"── {left} {'─' * fill}{' ' + right + ' ' if right else ''}──"[:width() + 2], "bold")


def minutes(m: float) -> str:
    return f"{m:g} min" if m < 90 else f"{m / 60:.1f} h"
