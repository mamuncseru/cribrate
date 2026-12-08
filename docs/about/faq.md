# FAQ

## Is a MATCH from `scan` a verification?

No. A MATCH shows that the number exists, once, in the outputs you
pointed at. It does not show that the file came from the right run, the
right code or the right method, or that the number is the right one for
its sentence. It is a lead. To keep a number checked, bind it with
[`values`](../guides/values.md) and guard its file with
[`rerun`](../guides/rerun.md).

## Why is there no LLM judge?

Because a model's silence is not evidence. An earlier design used a second
model as a referee and measured it on planted errors; independent review
found that unsound: a reviewer that flags everything scores perfectly
unless clean controls are scored too, planted single-token errors are not
the errors that matter, and the numbers are too small to mean anything
(2 of 4 planted errors caught is compatible with a detection rate from 7%
to 93%). A model's *finding* is welcome when it comes with something a tool
can check: a failing test, a counterexample. [Method](../method.md#why-there-are-no-model-reviewers-in-this-version).

## Can my assistant use cribrate?

Yes, and it should: scanning its own reports, writing tests, witnesses
and second implementations, fixing what checks find. It cannot answer,
sign or audit; there is no tool for that. [With AI assistants](../assistants/index.md).

## What if my assistant runs `cribrate answer` in a shell?

Nothing in cribrate can tell its keystrokes from yours on your machine.
The instructions forbid it; with a signers file, an answer counts only if
signed by an enrolled key, so an assistant without access to your key
cannot answer in your name. One that can read your key file can.
[What is and is not protected](../records.md#what-is-and-is-not-protected).

## Does my signature prove I read the brief?

No. It proves who signed which content, and it is accountable: it names
you, the content and the time. It does not prove attention. `cribrate
audit` exists to measure, over time, how often signatures hold up.

## Does a PASS in `cribrate verify` mean the checks pass?

It means a recorded result exists for exactly the files in front of you.
`verify` runs nothing. To see the checks pass, run `cribrate run --force`,
in a container if you do not trust the repository.

## Does a Lean proof mean the theorem in my paper is true?

It means the statement as formalized is proved from the standard axioms.
Whether that statement is the one in your paper is the *statement*
reading, which only a person can do. A true theorem about a slightly
different object passes every machine check.

## How much time does it save?

Not measured yet, and no figure is claimed. cribrate records how long
each answer and signature took, so the cost of verification is measured;
the saving needs a comparison that has not been run. The case study will
report the measured minutes, and only those.

## Is it on PyPI? Does it work on Windows?

Not on PyPI yet: install from GitHub ([Install](../get-started/index.md)).
The code is written to work on Windows and macOS and CI is set up for
them, but so far it has only been run on Linux.

## Does it replace peer review?

No. It does not judge whether a claim is new, important, or the right
claim to make. It makes the checkable parts checked, and the rest
explicit.

## Where does the name come from?

*cribrate* (verb, rare): to sift, from Latin *cribrum*, a sieve.
