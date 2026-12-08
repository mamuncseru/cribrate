# Why there is no score

There is no assurance level, no percentage verified, no badge. A single
number would put a proof read by a model next to a proof checked by a
kernel, and a reader would have no way to tell them apart.

Instead, every report gives, **for each need**, how it was established and
whether a named person signed:

```console
--8<-- "_transcripts/demo-status-claim.txt"
```

## What is measured instead

- **Your time.** Each answer and signature records how long it took, so
  the cost of verification is measured, not estimated.
- **How often signatures hold up.** `cribrate audit` draws a signed claim
  at random for a full manual audit and records the outcome. Every report
  prints the agreement rate with an exact lower confidence bound, and says
  plainly when there are no audits yet: "the reliability of this record is
  unmeasured".

!!! limit "Limit"

    How much time cribrate *saves* has not been measured, and no figure is
    claimed anywhere on this site. The evaluation plan (planted errors,
    timing, a comparison with an LLM verifier) is in
    [design v2, section 10](../design/design-v2.md).
