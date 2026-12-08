# rerun

The committed result files come out of the committed code.

| Establishes | Evidence | Tests itself by |
|---|---|---|
| execution | re-executed | (nothing to perturb: the comparison is exact by default) |

## When to use it

When a script writes result files that the text relies on (`results.csv`,
`summary.json`, a table) and you want to show they are not stale: the
command is run in a scratch copy **from which those files have been
deleted**, and what it writes is compared with what is committed.

It pairs naturally with [`values`](values.md): `rerun` shows the file
comes out of the code, `values` shows the text quotes the file.

## Minimal YAML

From [`docs/_fixtures/rerun`](https://github.com/mamuncseru/cribrate/tree/main/docs/_fixtures/rerun),
a seeded Monte Carlo estimate of pi:

```yaml title="cribrate/claims/pi-estimate.yml"
--8<-- "_fixtures/rerun/cribrate/claims/pi-estimate.yml"
```

| Option | Meaning |
|---|---|
| `run` | the command that regenerates the files |
| `produces` | the result files; each is deleted from the scratch copy first |
| `tolerance` | numbers may differ by this much (default: exact); printed on the brief |
| `files` | extra files whose change makes the result lapse |

## Real output

```console
--8<-- "_transcripts/rerun-run.txt"
```

```console
--8<-- "_transcripts/rerun-status.txt"
```

## How it fails

Edit one committed number by hand, as happens when a table is "touched up"
after a run:

```console
--8<-- "_transcripts/rerun-fail.txt"
```

Both checks catch it: `rerun` because the code no longer produces the
file, `values` because the text no longer matches the file.

## How it tests itself

The command must actually write each file in `produces`, because the old
copy is deleted first; a command that writes nothing fails with
*not written by the command*.

!!! limit "Limit"

    Same machine, same environment: this is not an independent
    reproduction, and the brief says so. A run that takes hours is better
    covered by tests plus a rerun of the analysis step than by regenerating
    the raw data; say so on the brief with `waive` or in the statement.

## What you will be asked

Nothing. `rerun` passes or fails.
