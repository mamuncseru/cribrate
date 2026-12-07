# The method

## The problem

For most of the history of science, checking a result cost less than
producing it. A referee could read in a week what took the author a year.
That ratio has inverted. A language model can draft a proof, an experiment
and its analysis in an afternoon, and a person who reads all of it
line by line falls behind without limit. Two responses are common and both
fail:

- **Read everything.** It does not scale, and tired reading is poor
  checking.
- **Trust the machine.** Fluent text is not evidence. A model that reviews
  its own work shares the blind spots that produced the error.

The way out is to stop treating "verified" as one property. A claim is
believed for several separable reasons, and they differ in who can
establish them.

## Principles

### 1. Decompose trust into obligations

A claim is trusted when a set of distinct questions has been answered. We
call them obligations. The standard ones:

| Obligation | The question | Who can discharge it |
|---|---|---|
| derivation | Does the conclusion follow from the hypotheses? | A proof assistant; otherwise a person |
| execution | Did this code, on this data, produce these numbers? | Tests, re-runs, independent re-scoring |
| protocol | Was the decision rule fixed before the result was seen? | Version history (the rule's commit precedes the run) |
| fidelity | Does the formal statement, or the code, say what the prose says? | A person |
| assumptions | Are the hypotheses the intended ones, and can they hold together? | A person, helped by a worked example |
| analysis | Does the verdict follow from the table? | A person |
| sources | Do the cited works exist and say what is attributed to them? | A person, by sampling |
| scope | What does the claim not say, and is that stated? | A person |

This is the structure of an assurance case, and of Toulmin's account of
argument, in which a claim rests on grounds through a warrant that can be
examined on its own [1]. Each kind of claim has a default set of
obligations; a project may add its own (novelty, ethics, units) or drop
one with a recorded reason.

### 2. Give each obligation to the cheapest checker that can be trusted with it

A proof assistant is a better judge of derivations than any reader, and it
does not tire. A person is the only judge of what a statement means and
whether it is the statement that matters. So the person's work on a
machine-checked theorem shrinks from reading the proof to reading the
statement and the definitions it depends on: the trusted base. This is the
discipline Pollack described for believing a machine-checked proof [2], and
it turns hundreds of pages into a few hours.

Where no machine can discharge an obligation, the person's work is made
small by structure, not by skipping: a sheet of separately checkable items,
the risky ones flagged, the rest sampled (principle 5).

### 3. Bind attention to content

A sign-off records who looked, when, for how long, and a cryptographic
digest of the statement, the artifacts and the sheet they looked at. When
any of them changes, the sign-off is stale and the level falls. This
removes the most common silent failure in fast-moving work: a result that
was checked, then edited, and still carries the old approval.

### 4. Independence is the resource, so record it

A second review is worth what it is independent of. A reviewer that was
shown the author's reasoning tends to return it confirmed. A model reviewing
the output of the same model shares its errors. The method therefore asks
for the reviewer to be named and for independence to be declared: the
reviewer did not produce the work and was given the artifacts, not the
author's conclusions. Level 2 requires one such review with no finding left
open. Level 4 requires a person other than the author.

### 5. Silence is evidence only from a calibrated reviewer

"The reviewer found nothing" means little until you know how often that
reviewer finds something that is there. Three estimates make this
quantitative, and the tool computes each:

- **Error seeding** [3]. Plant known errors before the review. If the
  reviewer catches 8 of 10 planted errors and reports 4 real ones, its
  detection rate is about 80% and about one real error remains. If it
  catches none, its silence carries no information.
- **Two independent reviewers** [4, 5]. If one finds 6 errors, the other 4,
  and 2 are common, the capture-recapture estimate of the total is 10.7,
  of which 8 have been found. No overlap means the reviewers are sampling
  different parts of a large population of errors.
- **Sampling** [6]. If a person checks 5 of 20 items drawn at random and
  all are right, up to 8 of the 20 may still be wrong at 95% confidence.
  The tool reports the exact bound, which is usually less comforting than
  intuition. Sampling earns its keep on long lists (30 clean items of 1000
  bound the defect rate near 10%); on short ones, check the flagged items
  and accept that the rest is cross-examined, not attested.

### 6. Fix the rule before the result

For empirical claims, the criterion that will count as failure is written
and committed before the run [7]. A rule that fires is recorded as fired,
including when the author thinks the rule was badly drawn. The protocol
obligation is discharged by the order of commits, which a machine can
check.

### 7. The level is computed, and failures are kept

No field in any file says "verified". The level is a function of the
recorded evidence and the fresh sign-offs. A failed check is a record like
any other: it sets the level to zero until the claim or the material
changes, and it stays in the history.

### 8. Responsibility stays with a person

A sign-off carries a person's name. Models are recorded as evidence and as
reviewers, never as signers. Whatever a machine contributed, a person
answers for the claim.

## What this does not give you

- **The tool records; it does not verify.** It cannot tell whether the
  person read the sheet or whether an evidence entry is true. It makes
  dishonesty explicit and carelessness visible, no more.
- **A digest covers the files you list.** A library, a compiler or a
  dataset that the claim depends on and that is not listed is outside the
  record.
- **A proof assistant checks the statement it was given.** If that
  statement is weaker than the prose, the proof is valid and the paper is
  wrong. This is why fidelity is a human obligation and is never dropped
  for a formal theorem.
- **Independence is declared, not measured.** Seeding (principle 5) is the
  way to test it.
- **The estimates rest on assumptions**: random sampling, reviewers that
  work independently, errors that are equally easy to find. Hard errors are
  under-counted by all three. Treat the numbers as lower bounds on what
  remains.
- **Level 3 is one person's judgement.** It is what an author can honestly
  claim alone. It does not replace level 4, or peer review.

## References

1. S. Toulmin, *The Uses of Argument*, Cambridge University Press, 1958.
2. R. Pollack, "How to believe a machine-checked proof", in *Twenty-Five
   Years of Constructive Type Theory*, Oxford University Press, 1998.
3. H. D. Mills, "On the statistical validation of computer programs", IBM
   Federal Systems Division, report FSC-72-6015, 1972.
4. D. G. Chapman, "Some properties of the hypergeometric distribution with
   applications to zoological sample censuses", *University of California
   Publications in Statistics* 1, 1951.
5. S. G. Eick, C. R. Loader, M. D. Long, L. G. Votta, S. Vander Wiel,
   "Estimating software fault content before coding", *Proc. ICSE*, 1992.
6. J. A. Hanley, A. Lippman-Hand, "If nothing goes wrong, is everything all
   right? Interpreting zero numerators", *JAMA* 249, 1983.
7. B. A. Nosek, C. R. Ebersole, A. C. DeHaven, D. T. Mellor, "The
   preregistration revolution", *PNAS* 115, 2018.
