# Checks that check themselves

The model that prepares a check is on the author's side, and a check that
cannot fail is worse than none: it looks like evidence. So wherever it can,
cribrate perturbs a check and watches whether it notices. A check that
would have passed whatever the work said is reported as
**COULD NOT FAIL** and establishes nothing.

| Check | How it tests itself | What you see when it is weak |
|---|---|---|
| [`command`](../guides/command.md) with `mutate:` | runs the tests against every single-token variant of the named files | variants nothing notices, grouped by line, as [questions](../guides/command.md#what-you-will-be-asked) |
| [`rule`](../guides/rule.md) | rescales each numeric column (×0, ×0.5, ×2, ×10, ×−1) and re-runs the rule | COULD NOT FAIL when no rescaling changes the verdict |
| [`differential`](../guides/differential.md) | requires at least five inputs, with differing reference answers | COULD NOT FAIL with fewer |
| [`values`](../guides/values.md) | refuses a quoted string too short to be located (fewer than three digits, occurring more than once, with no `near`) | COULD NOT FAIL |
| [`quote`](../guides/quote.md) | refuses quotations under five words | COULD NOT FAIL |
| [`citation`](../guides/citation.md) | refuses quotations under five words | FAIL |

Here is a rule that cannot fail, from the [rule guide](../guides/rule.md):

```console
--8<-- "_transcripts/rule-vacuous.txt"
```

And a comparison of two implementations on too few inputs, from the
[differential guide](../guides/differential.md):

```console
--8<-- "_transcripts/differential-vacuous.txt"
```

## Why mutation, and why not for statements

Mutation analysis is used here in its classical role: to measure whether a
test suite would notice a change in the code. It is deliberately **not**
used to judge whether a formal statement is the paper's. A proof is written
against its statement, so almost any change to the statement breaks the
proof, and "every mutant killed" would be the expected outcome for a wrong
statement too. That need is met only by a person reading.

!!! machine "Machine decides"

    Which variants the tests notice, whether a rule's verdict moves under
    rescaling, whether inputs differ. These are counted, not judged.

!!! you "You decide"

    Whether a variant that nothing noticed matters for the claim. Often
    it does not (an equivalent loop bound, a branch the claim never
    reaches); when it does, the answer is a better test, not a waiver.

!!! limit "Limit"

    Single-token variants are not the errors that matter most (a missing
    hypothesis, a definition that is correct but not the paper's). A suite
    that notices every variant is stronger than one that does not; it is
    not proof that the code is right.
