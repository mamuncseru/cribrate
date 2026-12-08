# differential

Two implementations, written independently, agree on many inputs.

| Establishes | Evidence | Tests itself by |
|---|---|---|
| fidelity | independent recomputation | requiring at least five inputs with differing reference answers |

## When to use it

For a `computational` claim, to show the code computes what the text
describes. The value of the check is the **independence** of the
reference: have it written by someone, or something, that has seen the
claim's sentence and not the candidate's code. An assistant is a good
author for it, given only the sentence.

## Minimal YAML

From [`examples/demo`](https://github.com/mamuncseru/cribrate/tree/main/examples/demo):

```yaml title="cribrate/claims/prime-count.yml (the differential check)"
- id: second-implementation
  type: differential
  reference: python code/reference.py {input}
  candidate: python code/count_primes.py {input}
  inputs: [0, 2, 3, 4, 10, 100, 121, 122, 1000, 30000]
  independent: "trial division, written from the claim's sentence only"
  files: [code/reference.py, code/count_primes.py]
```

| Option | Meaning |
|---|---|
| `reference`, `candidate` | command templates containing `{input}`; the last line of output is compared |
| `inputs` | the inputs; choose edge cases (0, 2, squares of primes and their neighbours) |
| `tolerance` | numbers may differ by this much (default: exact); printed on the brief |
| `independent` | one sentence on who wrote the reference and from what; printed on the brief |
| `files` | the files the result depends on; printed on the brief as a narrowing |

## Real output

```console
--8<-- "_transcripts/demo-run.txt"
```

## How it fails

Any input on which the two disagree fails the check, and the summary names
the first disagreement in the form `input I: reference R, candidate C`. A
reference or candidate that crashes or prints nothing is an ERROR.

## How it tests itself

With only three inputs, the check proves little:

```console
--8<-- "_transcripts/differential-vacuous.txt"
```

## What you will be asked

Nothing directly; the declared independence is printed on the brief under
*What nothing established*, because cribrate cannot check it.

!!! limit "Limit"

    Two implementations written from the same misunderstanding agree. The
    check is as strong as the independence sentence is true.
