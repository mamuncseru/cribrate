# lean

The Lean project builds, nothing in it sidesteps the kernel, and the named
theorems rest only on the standard axioms.

| Establishes | Evidence | Needs on your machine |
|---|---|---|
| derivation; assumptions (with a witness) | proof kernel | `lake` and `lean` on `PATH` (elan) |

## When to use it

For a `theorem-formal` claim whose proof is in Lean 4. It meets
*derivation* and, with a witness, *assumptions*. It never meets
*statement*: pair it with a [`reading`](reading.md) of the statement and
its definitions, every time.

## Minimal YAML

A complete Lean project with no dependencies, in
[`docs/_fixtures/lean`](https://github.com/mamuncseru/cribrate/tree/main/docs/_fixtures/lean):

```yaml title="cribrate/claims/odd-sum-formal.yml"
--8<-- "_fixtures/lean/cribrate/claims/odd-sum-formal.yml"
```

```lean title="formal/Tiny/Main.lean"
--8<-- "_fixtures/lean/formal/Tiny/Main.lean"
```

| Option | Meaning |
|---|---|
| `dir` | the Lean project (where `lakefile.toml` is) |
| `module` | what the axiom probe imports |
| `theorems` | the full names that state the claim |
| `witnesses` | theorems exhibiting a concrete object that satisfies every hypothesis; establishes *assumptions* |
| `statement_files` | files scanned for Lean conventions to check while reading (printed on the brief) |
| `build` | default `lake build`; `false` skips the build |
| `allow_axioms` | default `propext`, `Classical.choice`, `Quot.sound`; anything added is printed on the brief |

## Real output

!!! info "A snapshot, not checked in CI"

    CI has no Lean toolchain, so these transcripts are regenerated with
    `python tools/docs_transcripts.py --snapshots` on a machine that has one
    (Lean 4.35.0 here), and are not compared on every pull request.

```console
--8<-- "_transcripts/lean-run.txt"
```

The brief separates what the kernel established from what it did not, and
lists the Lean conventions found in the statement files (here one
truncated subtraction, in `oddNum`):

```markdown
--8<-- "_transcripts/lean-brief.txt"
```

## How it fails

Replace the last tactic with `sorry`:

```console
--8<-- "_transcripts/lean-fail.txt"
```

It also fails on a failed build, a local `axiom`, `native_decide`,
`implemented_by`, `unsafe`, `opaque`, a `debug.` option or
`autoImplicit true` anywhere in the project, and on any axiom outside
`allow_axioms`. If `lake` is not on `PATH`, the check is an **ERROR**
(exit 2), not a FAIL: a missing tool is not a verdict on the proof.

## How it tests itself

It does not mutate the proof or the statement, on purpose: almost any
change to a statement breaks its proof, so "every mutant killed" would be
expected for a wrong statement too ([why](../concepts/self-checking.md#why-mutation-and-why-not-for-statements)).
Its self-test is the scan for constructs that bypass the kernel, and the
axiom probe.

!!! limit "Limit: what a witness shows"

    A witness establishes *assumptions* only as well as it is written.
    cribrate checks that the witness theorem compiles on the standard
    axioms; it does **not** yet check that the witness uses the main
    theorem. The fixture's witness applies `sumOdd_eq` at `n = 3`; a
    witness that merely proved `1 ≤ 3` would pass the same way. Choose the
    witness inside the regime the paper is about, not at a degenerate
    corner, and read it as part of the statement reading.

## What you will be asked

One reading, from the paired [`reading`](reading.md) check:

!!! you "You decide"

    *Does the formal statement, with these definitions, say what the
    claim says? Check types, domains, quantifier order and every
    hypothesis.* Read the statement and its definitions, not the proof.
    The brief's list of conventions tells you where Lean can differ from
    the paper: truncated subtraction on ℕ, `x / 0 = 0`, `sqrt` and `log`
    outside their domain, sums that do not converge, coercions.

!!! tip "Cold builds"

    A project on Mathlib can take an hour to build cold. Set `timeout:` on
    the check (seconds; default 3600) and fetch the cache first with
    `lake exe cache get`. The case study's [Lean chapter](../case-study/05-lean.md)
    will report what that cost on a real project.
