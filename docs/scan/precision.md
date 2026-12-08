# Precision warnings

A short number like `0.1` or `3` rounds from many unrelated values. Finding
one in the outputs says little, so `scan` says so.

## The coincidence test

For each number, scan counts the artifact values within ten rounding steps
either side of it, at both scales (as written and ×100): 21 bins of the
number's own width. When **at least 15** values fall in that window, the
expected number of chance values in the number's own bin is at least
15/21, about 0.71, so under a Poisson model a chance match is more likely
than not. Then:

- several candidates are reported as **MATCH with a precision warning**,
  not AMBIGUOUS (they would all be ambiguous by chance);
- a single candidate carries the same warning;
- a warned MATCH is **always listed** in the text output, with its
  sentence, even when plain matches are elided.

From the demo:

```text
--8<-- "_transcripts/scan-demo.txt:32:35"
```

(That excerpt is from the [full output](../get-started/first-10-minutes.md#minutes-0-to-3-scan-a-report).)

## The warnings, by name

In `--json`, each number has a `warnings` list:

| Warning | Means |
|---|---|
| `chance` | the coincidence test above |
| `half-even` | matches only when halves round to even, not half up |
| `derived` | found as a difference of two values, not directly |
| `bound` | an inequality (`p < 0.001`), matched by satisfying values |

## What to do about one

1. **Give more digits.** `0.12` instead of `0.1` cuts the window tenfold.
2. **Name the source** in the sentence (the run, the split, the table).
3. **Bind it.** In a claim, a [`values`](../guides/values.md) entry ties
   the number to one file and key, and the search no longer matters.

!!! limit "Limit"

    Against large raw data (thousands of per-instance rows), almost every
    short number has a crowd, and most matches will carry the warning. The
    warnings are working as designed: the report is not scannable against
    raw data. [Making reports scannable](scannable-reports.md) shows the fix.
