# command and mutation

A command exits 0, and, with `mutate:`, the command would notice a change
in the code it is supposed to check.

| Establishes | Evidence | Tests itself by |
|---|---|---|
| execution | executed | running every single-token variant of the listed files |

## When to use it

Whenever a test suite or a script stands behind a claim. Without `mutate:`
the check passes on exit status alone, and the brief says that the
command's strength was not measured. With it, you learn which lines of the
code nothing pins down, which is where errors hide.

## Minimal YAML

From [`examples/demo`](https://github.com/mamuncseru/cribrate/tree/main/examples/demo):

```yaml title="cribrate/claims/prime-count.yml (the tests check)"
- id: tests
  type: command
  run: python -m pytest -q -p no:cacheprovider code
  mutate: [code/count_primes.py]
```

| Option | Meaning |
|---|---|
| `run` | a list (`[python, -m, pytest, -q, code]`, works everywhere) or a string (run by `bash`) |
| `expect` | a regular expression the output must also match |
| `mutate` | files to mutate; an entry may be `{path: ..., lines: [10, 80]}` to mutate only those lines |
| `max` | try at most this many variants, drawn reproducibly from all of them |
| `cross` | default `true`: a variant also counts as noticed when the claim's `values` or `differential` checks fail on it |

`lines`, `max` and `cross: false` narrow the check and are printed on the brief.

## Real output

```console
--8<-- "_transcripts/demo-run.txt"
```

*15 of 19 single-token variants are noticed (2 only by the claim's other
checks)*: the tests caught 13, the `number` and `second-implementation`
checks caught 2 more, and 4 survived. They become two questions, one per
line.

## How it fails

Change the sieve's loop bound from `int(n**0.5) + 1` to `int(n**0.5)`, so
it stops one step early:

```console
--8<-- "_transcripts/command-fail.txt"
```

```console
--8<-- "_transcripts/command-fail-status.txt"
```

The other checks show *not run yet* because `--only tests` ran just one.

## How it tests itself

Before any variant is tried, the command must pass in a clean scratch copy
of the project (the files git knows about, or the whole folder outside
git), and so must the claim's `values` and `differential` checks;
otherwise a broken copy would make every variant look detected. Then each
variant is written into the copy, the command is run, and the file is put
back.

Variants are single tokens: a comparison flipped (`<` to `<=`), an
arithmetic operator swapped, an integer changed by one, and a few word
pairs (`max(`/`min(`, `True`/`False`, `and`/`or`).

!!! tip "Large files"

    Mutation is serial: a 1,500-line file has thousands of variants. Use
    `lines:` to mutate the part that computes the claim, and `max:` to cap
    the count. Both are printed on the brief, so the signer sees the
    narrowing. A command that needs a project environment
    (a `.venv`, conda) must find it from the scratch copy too: use an
    absolute interpreter path or `launcher:` in `cribrate.yml`
    ([reference](../checks.md#how-commands-are-run-linux-macos-and-windows)).

## What you will be asked

One question per line with surviving variants, about a minute each plus
half a minute per variant:

```console
--8<-- "_transcripts/demo-question.txt"
```

!!! you "You decide"

    Is the difference harmless *for the claim*? `harmless` needs a written
    reason. If it matters, the right response is a test that tells the
    lines apart, which an assistant can write; the question then goes
    away on the next run.
