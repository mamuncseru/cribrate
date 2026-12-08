# git-order

The rule was fixed before the result existed: in the repository's history,
the registration was committed before every result file, and its text has
not changed since.

| Establishes | Evidence | Tests itself by |
|---|---|---|
| protocol | version history | (nothing to perturb: it reads the commit graph) |

## When to use it

For an `empirical` claim with a pre-registered rule or prediction. Write
the registration (what you will run, and what counts as each verdict),
commit it, then run and commit the results.

## Minimal YAML

From [`docs/_fixtures/order`](https://github.com/mamuncseru/cribrate/tree/main/docs/_fixtures/order):

```yaml title="cribrate/claims/registered.yml"
--8<-- "_fixtures/order/cribrate/claims/registered.yml"
```

```markdown title="notes/registration.md"
--8<-- "_fixtures/order/notes/registration.md"
```

| Option | Meaning |
|---|---|
| `before` | the registration file |
| `after` | result files that must first appear in a later commit |
| `frozen_until` | a marker; the text of `before` above it must be unchanged since its first commit (the results section below it may grow) |
| `pinned` | code files that must be unchanged since the registration |

## Real output

The transcript tool commits the registration and the code first, then the
results, with fixed dates, so the commit id is the same on every machine:

```console
--8<-- "_transcripts/order-run.txt"
```

## How it fails

A later "wording" commit changes *reaches* to *exceeds* in the registered
rule, above the marker:

```console
--8<-- "_transcripts/order-fail.txt"
```

It also fails when a result file was committed at or before the
registration, when a pinned file changed afterwards, when the registration
or result files have uncommitted changes, and (as an ERROR) in a shallow
clone, where first commits cannot be determined. In CI, check out with
`fetch-depth: 0`.

## What you will be asked

Nothing. `git-order` passes or fails.

!!! limit "Limit"

    This shows commit order in a repository the author controls, not
    wall-clock time: history can be rewritten before it is shared. Push the
    registration commit, or timestamp it externally, to make it binding.
    And a registration kept in a file git does not track (an untracked code
    header, a notebook cell) has no history at all; keep registrations in
    committed files from the start.
