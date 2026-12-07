# Protocols

One protocol per kind of check. Each says who prepares the material (this
can be a model), what the person does, and how long it should take. The
sheets are in [templates/](../templates).

## Statement audit (fidelity of a machine-checked theorem)

*Template: `statement-audit.md`. Typical time: 2 to 3 hours for a main
theorem, 20 minutes for a lemma.*

Prepared for you: the final theorem as stated in the proof assistant, and
every definition it depends on that is not from a standard library, each
with its file and line, a one-sentence reading in plain language, and one
question that would expose a wrong definition.

You do:

1. Read each definition against its plain reading. Tick it or write what is
   wrong.
2. Read the hypotheses. For each, ask: is it the one in the paper, and is
   it needed? Then ask whether all of them can hold at once, and exhibit
   one object that satisfies them. A theorem whose hypotheses cannot be met
   is true and empty.
3. Read the conclusion against the paper's sentence.
4. Read the list "what this theorem does not say" and add to it.
5. Do the worked example by hand.

You do not read the proof.

## Derivation check (a proof that is not machine-checked)

*Template: `proof-steps.md`. Typical time: 3 to 5 minutes per step checked.*

Prepared for you: the proof split into numbered steps, each citing the
earlier steps and outside results it uses, and the reviewer's list of the
steps most likely to hide an error.

You do:

1. Check every flagged step in full.
2. Draw a random sample of the rest (`warrant sample CLAIM derivation -n 5
   --always 4,9`) and check those.
3. Sign with the coverage (`--sampled 7 --of 24`). The record shows it was
   a sampled check, and `warrant sample` tells you what a clean sample
   bounds.

If the result matters and the sample cannot give a useful bound, the right
move is to formalize the proof and turn this into a statement audit.

## Execution (did the code produce the numbers)

No person needed. Record as machine evidence: the test suite, a re-run from
a clean checkout, and where possible a re-scoring of the reported result by
code that shares nothing with the code that found it.

## Protocol (pre-registration)

*Template: `preregistration.md`.*

Before the run, commit a page with the prediction, the rule that will count
as failure, the rule that will count as a downgrade, and the sizes and
budget. Results go below a line on the same page and the text above the
line is never edited. The evidence entry cites the two commits.

## Analysis check (does the verdict follow from the table)

*Template: `analysis-check.md`. Typical time: 15 to 30 minutes.*

You do:

1. Read the rule, then the table, then the verdict, in that order, and
   decide the verdict yourself before reading the author's.
2. Recompute one cell from the raw data.
3. Check that what was run is what was registered (sizes, counts, budget).

## Sources check

*Typical time: 5 minutes per source sampled.*

Prepared for you: a list with one line per citation: the claim attributed
to it and where in the source it is made.

You do: sample (`warrant sample CLAIM sources -n 8`), open each sampled
source, and confirm it exists and says that. Fabricated or misattributed
citations are the characteristic error of machine-written related work, so
this check is never dropped for a public claim.

## Scope check

*Typical time: 10 to 20 minutes.*

Write, in your own words, three things a reader might think the claim says
that it does not. If you cannot, you do not yet understand the claim well
enough to sign anything else.

## Independent review (cross-examination)

*Template: `referee-brief.md`.*

Give the reviewer the artifacts and the statement. Do not give it the
author's reasoning, confidence or summary. Ask for findings ranked by
severity, each with a concrete counterexample or failing input. Record the
number found and the number still open.

To calibrate a reviewer, plant errors first: change a sign, weaken a
hypothesis, swap a bound, in a copy. Then `warrant estimate seeded PLANTED
CAUGHT REAL_FOUND`. Do this once per reviewer and per kind of material,
not for every claim.

For an important claim, run two reviewers that cannot see each other and
compare their findings: `warrant estimate two-reviewers N1 N2 BOTH`.
