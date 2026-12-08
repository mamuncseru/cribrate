# citation

A cited work exists, has the title given, and its abstract contains the
quotation; a person then decides whether the quotation supports what is
attributed to it.

| Establishes | Evidence | Needs on your machine |
|---|---|---|
| sources | registry lookup (arXiv, Crossref) | network access the first time; results are cached in `.cribrate/` |

## When to use it

For a `literature` claim, and for the citations a paper leans on. An AI
assistant is good at preparing these entries (finding the identifier, the
exact title, a sentence of the abstract that carries the attribution);
the lookup and the match are the machine's.

## Minimal YAML

From [`docs/_fixtures/citation`](https://github.com/mamuncseru/cribrate/tree/main/docs/_fixtures/citation):

```yaml title="cribrate/claims/dqi-source.yml"
--8<-- "_fixtures/citation/cribrate/claims/dqi-source.yml"
```

| Field | Meaning |
|---|---|
| `id` | `arXiv:<id>` or `doi:<doi>` |
| `title` | the work's title; compared with the registry's (`title_threshold` on the check loosens it, and is printed on the brief) |
| `says` | what your text attributes to the work |
| `quote` | at least five words from its abstract that carry the attribution |
| `text` | optional: a local copy of the full text to search when the quotation is not in the abstract; flagged on the brief, because the author's side supplied it |

Titles are compared by word overlap (at least 0.8 by default).

## Real output

!!! info "A snapshot, not checked in CI"

    These transcripts query arXiv, so they are regenerated with
    `python tools/docs_transcripts.py --snapshots` and not compared on
    every pull request.

```console
--8<-- "_transcripts/citation-run.txt"
```

## How it fails

A work that does not exist, or whose title does not match, fails. A
quotation that is **not** in the abstract does not fail: the work may
still say it in the body, so the question becomes a longer one, asking
you to open the source. Here one word was added to the quotation:

```console
--8<-- "_transcripts/citation-missing.txt"
```

## How it tests itself

Quotations under five words could be found almost anywhere; a source
quoted that briefly **fails** the check (*the quotation is under five
words*).

## What you will be asked

When the quotation was found, a half-minute question:

```console
--8<-- "_transcripts/citation-question.txt"
```

When it was not, a few minutes with the source open:

```console
--8<-- "_transcripts/citation-missing-question.txt"
```

!!! you "You decide"

    Whether the quotation supports `says`. A quotation can be in the
    abstract and still not say what the sentence claims: weaker,
    conditional, or about a different setting.

!!! limit "Limit"

    Only abstracts are searched. Whether a claim is *new* (no prior work
    did it) is not something a citation check can show.
