# Scan: reading the statuses

`cribrate scan` finds every number in a Markdown report, sets aside the
ones that are context (years, section and equation numbers, citations,
seed counts, settings such as `lr = 0.1`), and looks each remaining number
up among the numbers in the run outputs. It needs no project, no claim
file and no setup, and **writes nothing**.

```console
$ cribrate scan REPORT.md --against runs/ [--against more/] [--all] [--json]
```

It reads JSON, JSON Lines, CSV, TSV and notebook outputs (`.ipynb`), and
Markdown reports. Every file it skips (hidden folders, binaries, formats it
does not read, files over 64 MB, files that do not parse) is counted with
its reason.

## The five statuses

```console title="examples/scan-demo"
--8<-- "_transcripts/scan-demo.txt"
```

| Status | Means | Typical cause | What to do |
|---|---|---|---|
| **MATCH** | exactly one artifact value rounds to the number, at the precision written | the number is sourced | nothing, unless it carries a precision warning |
| **AMBIGUOUS** | several files or keys hold a value that rounds to it | the same metric in several runs (the decoy rule) | name the run, split or key in the sentence, or bind it with [`values`](../guides/values.md) |
| **STALE** | it matches only files that have a newer version with a different value at the same key | a number copied from an old run | use the newer run, or say why the old one is meant |
| **NEAR** | nothing rounds to it, but a value is within 5% | a typo, a rounding slip, a different run | look once; fix it |
| **NO SOURCE** | nothing at all | a number that was never computed, or computed and not saved | compute it and save it, or delete it |

Numbers that are not result-like are **CONTEXT** and are not checked;
`--all` checks them too.

## How matching works

- **The report's own precision decides.** `0.947` matches any value that
  rounds (half up) to 0.947; `0.95` matches more.
- **Fractions and percentages.** A value at most 1 that is written with a
  decimal point is also tried ×100, so `93.1%` can match `0.9312`. Not
  under p-value keys (`p`, `p_value`, `q`, ...).
- **Older copies.** A directory or file whose name says it is older
  (`-old`, `_bak`, `-prev`, dated reruns) is a version of the current one;
  otherwise file times decide.
- **Bounds.** `p < 0.001` or `at least 90%` is matched by values that
  satisfy it within a factor of ten, never by rounding.
- **Derived numbers.** Next to a comparison word (*improves*, *gain*,
  *over*, *vs*, *points*, ...) a number with no direct source is tried as
  a difference of two values: "improves by 1.3 points" was found as
  94.22 − 92.90 in the demo. A derived match is always a candidate, never
  better than a direct one, and carries the `derived` warning.

The full rules are in the module text of `src/cribrate/scan.py`.

!!! machine "Machine decides"

    Which numbers exist in the outputs and where. That is all a scan
    decides, and it decides it the same way on every machine.

!!! limit "Limit: a MATCH is a lead, not a verdict"

    A number found by searching shows only that the value exists
    somewhere in the artifacts, not that it was computed correctly or is
    the right number for its sentence. To keep a number checked as the work
    changes, bind it in a claim with [`values`](../guides/values.md) and
    guard its file with [`rerun`](../guides/rerun.md).

## Exit status

| Exit | When |
|---|---|
| 0 | every checked number is MATCH |
| 1 | at least one number is AMBIGUOUS, STALE, NEAR or NO SOURCE |
| 2 | usage error: a missing file, a report that is not Markdown |

## More

- [Precision warnings](precision.md): why `0.1` and `3` match by chance.
- [Making reports scannable](scannable-reports.md): emit summary JSON.
- [Scan in CI](ci.md), and `--json` for assistants.
