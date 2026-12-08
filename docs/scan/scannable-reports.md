# Making reports scannable

A report quotes **summaries**: means over instances, best-of-five, a ratio
of two runs. The outputs often hold only the **raw data**, one row per
instance, and the summary is printed to the terminal and lost. Then scan
has nothing to match, and what it does match is chance.

The fix is one small habit: **every script that prints a table the report
quotes also writes it to a JSON file**, at full precision.

## Before: a report against per-instance rows

From [`docs/_fixtures/summary`](https://github.com/mamuncseru/cribrate/tree/main/docs/_fixtures/summary).
The report quotes six means; `runs/instances.csv` has twelve rows, four per
size:

```markdown title="attack-scan.md"
--8<-- "_fixtures/summary/attack-scan.md"
```

```console
--8<-- "_transcripts/summary-before.txt"
```

Every mean is NEAR some single instance (an accident), the sizes are
AMBIGUOUS between four rows each, and the two matches are chance.

## The habit: write what you print

```python title="code/summarize.py"
--8<-- "_fixtures/summary/code/summarize.py"
```

Three choices in that script matter:

- **Full precision.** The report rounds; the summary does not. A summary
  rounded to four places can round a half the wrong way (`0.59205` stored
  as `0.592`), and then the report's correct `0.5921` would be NEAR.
- **The settings the report names** (`m`) are in the summary too, so
  "at m = 60" has a source.
- **A fixed path** (`results/summary.json`), committed with the code.

## After

```console
--8<-- "_transcripts/summary-after.txt"
```

## Keep it true: guard the summary

A summary file can itself go stale. Two checks keep it honest: `rerun`
regenerates it from the raw data in a scratch copy and compares, and
`values` binds the quoted numbers to it.

```yaml title="cribrate/claims/attack-means.yml"
--8<-- "_fixtures/summary/later/attack-means.yml"
```

```console
--8<-- "_transcripts/summary-guard.txt"
```

!!! tip "Ask your assistant for it"

    "Every table you print, also write to `results/NAME.json` at full
    precision, and say in the report which file each number comes from."
    is a one-line instruction that makes every later scan useful. The
    [assistant instructions](../assistants/index.md) already ask assistants
    to scan their reports before handing them in.
