# reading

A named person read exactly this text and judged it. The part only a
person can do, made explicit and small.

| Establishes | Evidence | Tests itself by |
|---|---|---|
| one of statement, derivation, fidelity, sources, analysis | read by a person | bound to the text read: it lapses when the text changes |

## When to use it

- **statement**, always, for a `theorem-formal` claim: the formal
  statement and its definitions, not the proof.
- **derivation**, for a proof on paper (`theorem-prose`).
- **fidelity**, **sources**, **analysis**, where no machine check fits:
  code read against the text, a source read in full, a rule's code read
  against its registration.

Keep each reading to what fits in one sitting. Split a long one into
several checks; each is one question.

## Minimal YAML

From [`docs/_fixtures/reading`](https://github.com/mamuncseru/cribrate/tree/main/docs/_fixtures/reading):

```yaml title="cribrate/claims/odd-sum.yml"
--8<-- "_fixtures/reading/cribrate/claims/odd-sum.yml"
```

| Option | Meaning |
|---|---|
| `establishes` | the need this reading meets |
| `files` | paths, or `{path, lines: [a, b]}` |
| `minutes` | the estimate shown (default: non-blank lines ÷ 6, at least 3) |
| `question` | replaces the default question for the need (printed on the brief) |

## Real output

```console
--8<-- "_transcripts/reading-run.txt"
```

## What you will be asked

```console
--8<-- "_transcripts/reading-question.txt"
```

!!! you "You decide"

    The default question for each need:

    | Need | Question |
    |---|---|
    | statement | Does the formal statement, with these definitions, say what the claim says? Check types, domains, quantifier order and every hypothesis. |
    | derivation | Does each step follow from the steps and results it cites? |
    | fidelity | Does this code compute what the claim describes? |
    | sources | Does each source say what is attributed to it? |
    | analysis | Does the verdict follow from the data under the registered rule? |

    Answer in `cribrate next`, with the files open (`o`). The time the
    question is on screen is recorded as the reading time, so open it,
    read, and answer before leaving the screen.

## How it fails

A reading does not fail by itself; `it-does-not` is an answer that makes
the claim fail until the text changes. When the text read changes, the
answer lapses and the question comes back.

## How it tests itself

The record is bound to the digest of exactly the lines read. There is no
other self-test: a reading is as good as the reader.

!!! limit "Limit"

    A recorded answer shows who answered and how long the screen was open,
    not how carefully they read.
