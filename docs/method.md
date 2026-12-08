# The method

## The problem

Checking a result used to cost less than producing it. With AI assistants
that has inverted: a proof, an experiment and its write-up can be drafted
in an afternoon, and one person reading everything falls behind without
limit. The two easy responses both fail. Reading everything does not scale.
Asking a model whether the work is right produces fluent agreement, from a
reviewer that shares the author's blind spots.

## Principles

### 1. Split trust into what a claim needs

A claim is believed for separable reasons, and they differ in who can
establish them. The tool calls them the claim's *needs*.

| Need | Question | Established by |
|---|---|---|
| derivation | Does the conclusion follow? | A proof kernel; otherwise a person |
| statement | Does the formal statement say what the paper says? | A person, reading the statement and its definitions |
| assumptions | Can the hypotheses hold together? | A kernel-checked witness |
| execution | Did this code produce these numbers? | Tests, re-running, recomputation |
| fidelity | Does the code compute what the text describes? | A second, independent implementation |
| protocol | Was the rule fixed before the result? | Version history |
| analysis | Does the verdict follow from the data? | Executing the rule |
| sources | Do the cited works exist and say that? | A registry lookup and a quotation; a person for whether the quotation supports the attribution |

### 2. Models prepare, tools decide

A model writes the test, the witness, the rule's code, the quotation. The
verdict comes from something that cannot be talked into it: a kernel, an
exit status, a comparison of numbers, a string match, a commit graph. This
is where the saving comes from: the person no longer checks the work, only
that the checks are the right ones.

### 3. Check the checks

The model that prepares a check is on the author's side, and a check that
cannot fail is worse than none. So each check is perturbed where that is
possible: code is mutated token by token and must make the tests fail; a
decision rule must change its verdict under some rescaling of the data; a
comparison of two implementations must cover inputs with different
answers; a quotation must be long enough to mean something. A check that
fails this is reported as one that *could not have failed* and establishes
nothing.

Mutation analysis is used here in its classical role, to measure a test
suite [1, 2]. It is deliberately **not** used to judge whether a formal
statement is the paper's: a proof is written against its statement, so
almost any change to the statement breaks the proof, and "every mutant
killed" would be the expected outcome for a wrong statement too.

### 4. Bind everything to content

A result, an answer and a signature are each an immutable record carrying
a digest of what it was about. Nothing is stored as state: where a claim
stands is computed from its file, the files it names and the set of
records. Change the statement, a file a check reads, the check itself or
an answer, and what was about the old content no longer applies; put the
content back and it applies again. Answers are keyed on the text at issue
and not on line numbers, so an edit elsewhere does not reopen them. A
signature lists the records it covers, so removing one of them is visible.
The format is described in [records.md](records.md).

### 5. No score

There is no assurance level. A single number would put a proof read by a
model next to a proof checked by a kernel. The report gives, for each
need, how it was established (proof kernel,
recomputed, re-executed, independent recomputation, registry lookup,
version history, read by a person) and whether a named person signed.

### 6. The person's part is explicit, small and never zero

Three things reach the person: questions (one point each, with the lines
at issue; the answer that lets a check pass requires a written reason, and
`unsure` sets a question aside without resolving it), readings (exact files
and lines; for a formal theorem the statement and definitions, with the
places flagged where Lean's conventions can differ from the paper's:
truncated subtraction, division by zero, coercions, sums that do not
converge), and the brief. Having no questions waiting never means that a
formal statement goes unread: that reading is something the claim needs [3].

### 7. Measure the method

Whether a signed claim would survive a full manual audit is an empirical
question. `cribrate audit` draws a signed claim at random; the outcome is
recorded and the agreement rate, with an exact lower confidence bound, is
printed in every report. With no audits the report says that its
reliability is unmeasured. The time each answer and signature took is
recorded for the same reason.

## Why there are no model reviewers in this version

An earlier design used a second model as a referee and estimated its
reliability by planting errors. Independent review of that design found it
unsound in three ways. A reviewer that flags everything scores perfectly
unless clean controls are scored too. Planted single-token errors are not
the errors that matter (a missing hypothesis, a definition that is correct
but not the paper's). And the numbers are too small to mean anything:
catching 2 of 4 planted errors is compatible with a true detection rate
anywhere from 7% to 93%; showing 80% at 95% confidence takes 14 caught of
14. A model's silence is therefore not counted as evidence here. A model's
*finding* is useful when it comes with something a tool can check: a
failing test, a counterexample, a differing output. That is how a model
should be used alongside this tool: to write more checks.

## What it does not give you

- **It records what was run; it cannot know what was not.** Which runs
  entered a data file, whether a rule was written after pilot runs, and
  whether the code of a rule matches the registered prose are outside it.
  `git-order` shows commit order in a repository the author controls;
  push or timestamp the registration externally to make it binding.
- **A kernel checks the statement it was given.** A true theorem about a
  slightly different object passes every machine check. Only the statement
  reading stands in the way.
- **A quotation match shows the sentence exists**, not that it supports
  the attribution. That is one short question per source.
- **`rerun` is the same machine and environment**, not an independent
  reproduction.
- **A signature shows who, not how carefully.** Without a signers file a
  signature is a typed name, and is labelled so. With one, nobody can
  answer or sign in an enrolled person's name without that person's key,
  and a reader can check this offline. Neither stops an assistant or other
  software on the signer's own machine from using a key kept in a file,
  and no signature proves attention. That only the person runs `answer`,
  `next` and `sign` remains a rule of conduct. See
  [records.md](records.md) for exactly what is and is not protected.
- **It does not judge whether the claim is new, important, or the right
  claim.**

## References

1. R. A. DeMillo, R. J. Lipton, F. G. Sayward, "Hints on test data
   selection: help for the practicing programmer", *Computer* 11(4), 1978.
2. R. Just et al., "Are mutants a valid substitute for real faults in
   software testing?", *Proc. FSE*, 2014.
3. R. Pollack, "How to believe a machine-checked proof", in *Twenty-Five
   Years of Constructive Type Theory*, Oxford University Press, 1998.
4. B. A. Nosek, C. R. Ebersole, A. C. DeHaven, D. T. Mellor, "The
   preregistration revolution", *PNAS* 115, 2018.
5. R. Parasuraman, D. H. Manzey, "Complacency and bias in human use of
   automation: an attentional integration", *Human Factors* 52, 2010.
