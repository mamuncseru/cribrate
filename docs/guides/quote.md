# quote

A quotation occurs word for word in a local file.

| Establishes | Evidence | Tests itself by |
|---|---|---|
| sources | text match | refusing quotations under five words |

## When to use it

When the source is a file you have: a lab notebook, a downloaded paper as
text, meeting notes, a log. Matching ignores differences in whitespace.

## Minimal YAML

From [`docs/_fixtures/quote`](https://github.com/mamuncseru/cribrate/tree/main/docs/_fixtures/quote):

```yaml title="cribrate/claims/notebook-says.yml"
--8<-- "_fixtures/quote/cribrate/claims/notebook-says.yml"
```

```text title="sources/lab-notebook.txt"
--8<-- "_fixtures/quote/sources/lab-notebook.txt"
```

## Real output

```console
--8<-- "_transcripts/quote-run.txt"
```

## How it fails

Paraphrase instead of quoting (*vanishes* for *disappears entirely*):

```console
--8<-- "_transcripts/quote-fail.txt"
```

## How it tests itself

Two words prove nothing:

```console
--8<-- "_transcripts/quote-vacuous.txt"
```

## What you will be asked

Nothing from `quote` itself. Whether the quotation supports the claim is a
judgement; if it needs one, add a [`reading`](reading.md) with
`establishes: sources`.
