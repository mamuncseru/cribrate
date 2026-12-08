# What just happened

The ten minutes of the [first demo](first-10-minutes.md) used every idea in
cribrate once. Here they are by name; each links to its full page.

## 1. A claim is split into what it needs

The demo's claim is *computational*, and a computational claim needs two
things: **execution** (this code produced this number) and **fidelity**
(the code computes what the sentence says). A formal theorem needs a
derivation, a statement and assumptions; an experiment needs execution, a
protocol and an analysis. Each need is established by a check of a type
that can establish it, and the claim file cannot say otherwise.
[Needs and kinds](../concepts/index.md).

## 2. Machines gave the verdicts

`number` recomputed 78,498 and compared strings. `second-implementation`
compared two programs on ten inputs. `tests` read an exit status. No model
was asked anything. [Models prepare, tools decide](../concepts/models-prepare.md).

## 3. The checks were checked

The test suite passed, but cribrate also ran it against 19 single-token
variants of the code and found 4 it did not notice. A check that cannot
fail establishes nothing, so a check that *could not have failed* is
reported as COULD NOT FAIL, and a weak one becomes questions.
[Checks that check themselves](../concepts/self-checking.md).

## 4. Only real questions reached you

Two questions, about four minutes, each with the exact line and variants.
Nothing asked you to re-read the whole code.

## 5. The brief said what nothing established

The brief listed the declared independence of the reference (a sentence
in the claim file, not something cribrate can check), "that the claim
matters, is new, or is the right claim to make", and every option in the
claim file that makes a check cover less.

## 6. Everything is a record, bound to content

`cribrate run` wrote result records under `cribrate/records/`: immutable
files named by their own digest, each about a digest of exactly what was
checked. Run it again and nothing runs, because nothing changed. Your
answers and signature will be records of the same kind, signed with your
SSH key if you enrol one. [Records and signatures](../concepts/records.md).

```mermaid
stateDiagram-v2
    direction LR
    [*] --> NOT_RUN: claim file written
    NOT_RUN --> PASS: cribrate run
    NOT_RUN --> ASK: run finds questions
    ASK --> PASS: you answer
    PASS --> SIGNED: cribrate sign
    SIGNED --> OUT_OF_DATE: statement, file, check or answer changes
    PASS --> OUT_OF_DATE: content changes
    OUT_OF_DATE --> PASS: cribrate run (and re-answer what lapsed)
    OUT_OF_DATE --> SIGNED: content put back
```

## 7. There is no score

At no point did you see a percentage or a level. Each need says *how* it
was established (recomputed, independent recomputation, executed, proof
kernel, read by a person, ...) and whether someone signed.
[Why there is no score](../concepts/no-score.md).

!!! limit "Limit"

    What a machine cannot judge stays yours: whether the claim is the right
    one, whether the formal statement is the paper's, whether a quotation
    supports what it is cited for. cribrate makes those parts explicit and
    small. It never makes them zero.
