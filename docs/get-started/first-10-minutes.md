# Your first 10 minutes

Two demos ship with the repository. The first needs no setup at all; the
second walks one claim from its file to the point where only you can
decide. Get them with:

```console
$ git clone https://github.com/mamuncseru/cribrate
$ cd cribrate/examples
```

Everything below is the real output of the commands shown, produced by
`tools/docs_transcripts.py` and checked in CI, so if it differs on your
machine, that is a bug worth [reporting](https://github.com/mamuncseru/cribrate/issues/new/choose).

## Minutes 0 to 3: scan a report

`scan-demo/` holds an overnight write-up an assistant might leave you
(`mixup-ablation.md`) and the run outputs it was written from (`runs/`):
three seeds each of Mixup and CutMix, an older copy of one run, and a
summary table. Ask cribrate where each number came from:

```console title="examples/scan-demo"
--8<-- "_transcripts/scan-demo.txt"
```

Read it from the top. Each flagged number comes with its line and column,
the sentence it is in, and why it was flagged:

| Status | Here | What to do |
|---|---|---|
| **NO SOURCE** | the effect size `d = 0.41` | It was never computed. Compute it, or delete it. |
| **STALE** | `93.1%` is in `runs/cutmix-s2-old/` only | Use the newer run's 92.4%, or say why the old run is meant. |
| **NEAR** | `1.83` is 0.71% from the mean loss 1.843 | A typo or a rounding slip. One look. |
| **AMBIGUOUS** | `0.947` is the validation accuracy of two runs | Say which run the sentence means. |
| **MATCH** | nine numbers have exactly one source | A lead, not a verdict (below). |

The exit status is 1 because numbers are flagged, so the same command works
as a CI gate ([Scan in CI](../scan/ci.md)).

!!! machine "Machine decides"

    Whether each number exists in the outputs, at the precision it is
    written, and whether that is unique, older or merely close. `scan`
    writes nothing and asks no model.

!!! limit "Limit"

    A MATCH shows that the number is somewhere in `runs/`, not that it is
    the right number for its sentence or that it came from the right
    method. Four of the nine matches carry a **precision warning**: values
    like `0.1` or `3` round from many unrelated values, so a match is likely
    by chance. [Precision warnings](../scan/precision.md) explains the test.

## Minutes 3 to 10: one claim, checked and briefed

`demo/` is a project with one claim: *there are 78,498 primes below one
million*. Its claim file names three checks:

```yaml title="examples/demo/cribrate/claims/prime-count.yml"
--8<-- "examples/demo/cribrate/claims/prime-count.yml"
```

`tests` runs the test suite, and with `mutate:` also every single-token
variant of `count_primes.py`, to see whether the tests notice.
`number` recomputes the quoted 78,498. `second-implementation` compares the
sieve with an independent trial-division reference on ten inputs.

### Tell cribrate who you are

Once per machine. Your name goes on your answers and signatures; without a
signing key it is labelled *unsigned name* wherever it is shown
([Records and signatures](../concepts/records.md)).

```console
$ cd demo
$ cribrate identity --name "Your Name"
```

### See where things stand, then run

`cribrate` on its own is `cribrate status`: every claim, its state, and the
next step.

```console title="examples/demo"
--8<-- "_transcripts/demo-status-before.txt"
```

```console
--8<-- "_transcripts/demo-run.txt"
```

Two checks pass. The tests pass too, but 4 of the 19 variants of the code
were not noticed by anything, so the check asks. Those four variants, grouped
by line, are two questions for you:

```console
--8<-- "_transcripts/demo-status.txt"
```

### Answer the questions

`cribrate next` shows the waiting questions one per screen, times each
answer, and records it under your name. This is the first question as
`cribrate inbox` prints it (`next` adds a line of keys at the bottom:
`y` harmless, `n` matters, `u` unsure, `o` open the file, `s` skip,
`q` stop):

```console
--8<-- "_transcripts/demo-question.txt"
```

!!! you "You decide"

    Is the variant harmless for the claim, or does it matter? A `harmless`
    answer lets the check pass, so it needs a written reason. If it matters,
    the fix is a test that tells the two lines apart, which an assistant can
    write; the question then disappears on the next `cribrate run`. `unsure`
    sets a question aside and it stays visibly open.

    These questions are yours: this site does not suggest answers, and
    neither may an assistant.

```console
$ cribrate next
```

### Read the brief, and sign

The brief is the one page to read before signing: what machines
established, what you decided, and what **nothing** established. Here it
is before the questions are answered:

```markdown
--8<-- "_transcripts/demo-brief.txt"
```

When the questions are answered and the brief reads right to you:

```console
$ cribrate sign prime-count
```

The signature covers the claim, the checks and every result and answer on
the brief, by digest. Edit the statement, a checked file, a check or an
answer, and it stops applying, and `cribrate status` says which.

### What CI sees

`cribrate check` exits 1 when a claim fails or a public claim is unsigned.
Before you sign, the demo's public claim is open:

```console
--8<-- "_transcripts/demo-check.txt"
```

## Where next

- [What just happened](what-just-happened.md): the ideas behind those ten
  minutes, on one page.
- [Guides](../guides/index.md): one page per check type, for your own claims.
- [With AI assistants](../assistants/index.md): let your assistant run
  `scan` and prepare checks, without ever answering for you.
