# values

Every number quoted in the text is recomputed, and the recomputed value,
formatted as the text writes it, must equal the text.

| Establishes | Evidence | Tests itself by |
|---|---|---|
| execution | recomputed | refusing strings too short to be located |

## When to use it

For every number a reader will quote: the headline result, the table
cells, the constants in the abstract. Unlike [`scan`](../scan/index.md),
which searches for a number, `values` is **bound**: this number, from this
file and key (or this command), in this sentence.

## Minimal YAML

```yaml
- id: numbers
  type: values
  values:
    # from a command: its last line of output
    - {text: "78,498", run: "python code/count_primes.py 1000000", format: "{:,}"}
    # from JSON, with a dotted key; checked in a file, near a phrase
    - {text: "0.948", json: data/out.json, key: threshold.k8, format: "{:.3f}", in: [paper/main.tex], near: "threshold"}
    # from one CSV row
    - {text: "96.50", csv: data/scan.csv, where: {m: 100}, column: best, format: "{:.2f}", in: [notes/results.md]}
```

| Field | Meaning |
|---|---|
| `text` | the number exactly as written in the text |
| `run` / `json` + `key` / `csv` + `where` + `column` | where the value comes from; `where` must select exactly one row; list indices in `key` are numbers (`1.dqi_mean`) |
| `format` | a Python format string applied to the value (`{:,}`, `{:.3f}`, `{:.1%}`) |
| `in` | files the text must occur in (default: the claim's statement) |
| `near` | a phrase that must be in the same paragraph |

## Real output

The demo's `number` check, and a second example that quotes means from a
JSON summary in a Markdown file
([Making reports scannable](../scan/scannable-reports.md)):

```console
--8<-- "_transcripts/demo-run.txt"
```

```console
--8<-- "_transcripts/summary-guard.txt"
```

## How it fails

The claim file says 78,499 where the code gives 78,498:

```console
--8<-- "_transcripts/values-fail.txt"
```

It also fails when the number does not occur in a file under `in`, or
occurs there but not in a paragraph containing `near`.

## How it tests itself

A quoted string with fewer than three digits that occurs more than once,
with no `near` to say which occurrence is meant, could be matched anywhere;
the check reports COULD NOT FAIL and asks for `near`.

!!! tip "LaTeX"

    `values` matches the text literally. A number typeset as `1{,}304` or
    with thin spaces in a `.tex` file does not equal `1,304`; quote it as it
    is written in the source.

## What you will be asked

Nothing. `values` passes or fails.
