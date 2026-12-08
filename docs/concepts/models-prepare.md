# Models prepare, tools decide

An AI assistant is very good at writing the things a check needs, and
unreliable as the judge of whether the work is right: it is fluent, it
shares the author's blind spots, and its silence proves nothing. cribrate
uses it for the first and never for the second.

| Who | Does | Never does |
|---|---|---|
| **The assistant** | writes tests, Lean witnesses, rule expressions, second implementations, number bindings, quotations; runs `scan`, `lint`, `run`, `status`; fixes what checks find | answers a question, signs, audits, edits records or signers, loosens a check to make it pass |
| **A deterministic tool** | gives every verdict: a proof kernel, an exit status, a recomputed number compared as a string, a commit graph, a registry lookup, a word-for-word match | asks a model |
| **You** | answer the questions checks could not decide, read what only a person can judge, read the brief, sign | re-check what a machine already established |

## Why this saves time

You no longer check the work. You check that the checks are the right
ones, and you decide the few points where a machine cannot. The saving
comes from the machines doing the dull part, not from trusting a model's
opinion.

!!! machine "Machine decides"

    Whether a number recomputes, a test fails, a proof type-checks without
    `sorry`, a commit came first, a quotation is in an abstract. These are
    facts a tool establishes the same way every time.

!!! you "You decide"

    Whether a surviving code variant matters, whether a quotation supports
    the sentence it is cited for, whether the formal statement is the
    paper's, whether a derivation step follows. These are judgements, and
    an answer that lets a check pass needs a written reason.

## What a model's finding is worth

A model's *finding* is useful when it comes with something a tool can
check: a failing test, a counterexample, two outputs that differ. That is
how to use a model alongside cribrate: ask it to write more checks, and
let the checks speak. [Method: why there are no model reviewers](../method.md#why-there-are-no-model-reviewers-in-this-version)
gives the reasons in full.

!!! limit "Limit"

    The rules for assistants are instructions to a cooperative assistant,
    not a control. Software on your own machine that can read your signing
    key can sign with it. The controls are the checks themselves and the
    signed records; that only you run `answer`, `next` and `sign` remains
    a rule of conduct. [Records and signatures](records.md) says exactly
    what is and is not protected.
