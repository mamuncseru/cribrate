# Case study: verifying CRT-DQI

This section follows cribrate through the verification of one real piece
of AI-assisted research, from the first scan to the owner's signature. It
is written **from the run as it happens**: each chapter is filled in from
the run's own records and transcripts, pinned to a commit of the CRT-DQI
repository and dated. Until then a chapter says what it will cover, and
nothing more.

!!! info "In progress"

    No chapter has been written from the run yet. No result, time or count
    on these pages is an estimate passed off as a measurement: when a
    number appears, it comes from the records.

## The research

[Decoded Quantum Interferometry](https://arxiv.org/abs/2408.08292) (DQI)
turns an optimization problem into a decoding problem. Its best-known
regime, Optimal Polynomial Intersection, lives on Reed-Solomon codes over
a finite field. **CRT-DQI** moves that problem to the integers: find an
`x < X` that lands in as many target residue sets `F_i mod p_i` as
possible. The decoder DQI then needs turns out to be the continued-fraction
algorithm.

The work was done by its author with AI assistants over several months, in
an open research notebook. What is to be verified:

| Part | What it is | Who can establish it |
|---|---|---|
| The formal core | a Lean 4 development (21 files, about 6,200 lines) of the main theorem, the decoder and the advantage window | the Lean kernel; the owner reads the statement and definitions |
| The code | the decoder, exact numerical validation, parameter tables, and two classical attacks, with tests | tests with mutation, reruns, bound numbers |
| The attacks | pre-registered kill rules for a sampling attack and a lattice attack | the rules executed on the data; commit order |
| The paper | a draft with a parameter table, numbers in the abstract and 36 references | numbers bound to result files; citations looked up |
| The prose | the gate-level construction and running times that Lean does not cover | the owner, reading |

## Scope, as the owner decided it

- **In the signed set:** about a dozen claims covering the formal core,
  the code, the attacks, the paper's numbers and the literature.
- **Deferred and visibly unsigned:** the prose reading of the parts Lean
  does not cover (the circuits at gate level, running times, the limit
  corollaries). Until the owner reads them, that claim stays unsigned, and
  the repository and this case study say so.
- **Excluded:** the vector extension of CRT-DQI, listed as not verified.
- **Paper text:** where the run shows the paper's text is out of step with
  the results, an AI drafts the correction after the run has recorded it,
  and the owner approves the wording.

## What this case study will not claim

- That anything is "human verified" before the owner has signed it.
- That an author's signature is independent review: the signer is the
  author, and the brief says so.
- Any time saved by cribrate. Only measured minutes are reported, with no
  counterfactual.
- That Lean covers gate-level circuits or running times.
- That a novelty statement is verified.

## Chapters

<div class="grid cards" markdown>

-   **1 · [The project and the stakes](01-project.md)**
-   **2 · [Cutting a standalone repo](02-standalone-repo.md)**
-   **3 · [First scan](03-first-scan.md)**
-   **4 · [Writing the claims](04-claims.md)**
-   **5 · [The Lean theorem](05-lean.md)**
-   **6 · [Mutation on the decoder](06-mutation.md)**
-   **7 · [Attacks and their pre-registrations](07-attacks.md)**
-   **8 · [The paper's numbers](08-paper-numbers.md)**
-   **9 · [Literature](09-literature.md)**
-   **10 · [The human sessions](10-human-sessions.md)**
-   **11 · [Signing and verify](11-signing.md)**
-   **12 · [Results: the numbers and what was caught](12-results.md)**
-   **13 · [What cribrate got wrong](13-what-went-wrong.md)**

</div>
