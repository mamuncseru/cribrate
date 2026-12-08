# cribrate: two-page summary

*For contributors and funders. This summarises [design-v2.md](design-v2.md)
(revision 3) and the survey in [landscape.md](landscape.md). Where this
page and design-v2 differ, design-v2 holds. Nothing here is built unless it
says so.*

## The problem

AI assistants produce research output (experiment runs, analyses, draft
papers, Lean proofs, literature summaries) faster than the person
responsible for it can review it. Venues and publishers still require a
named human to take responsibility: ICLR 2026 makes authors responsible
for LLM output, and Springer Nature says accountability "cannot be
delegated to AI systems". None of these policies gives that person a
method.

Much of the expert's time goes on finding dull errors: a number in the
report that does not match the log, a figure from a stale run, a citation
that does not say what the draft says. Published evidence (landscape.md,
section 2, with sources in section 9):

- In a study of nine research agents (arXiv 2610.38691, 256 hand-labelled
  numerical claims), about four in five unsupported numbers were real
  values taken from the wrong run, metric or experiment. A deterministic
  checker certified claims at over 90% precision (78 of 85); an LLM
  verifier accepted about three times as many misattributed numbers.
- In the Study Contracts work (arXiv 2610.11754), a rule-based checker
  caught all 8 registered mutations; LLM judges flagged 104 of 144 mutated
  cases. The authors say this is not a head-to-head comparison.
- A manual audit of 96 agent-generated repositories (ReAgent, arXiv
  2609.22111) found 28 with at least one static issue, and 8 that
  reproduced their reported numbers despite static inconsistencies: a
  re-run number is not necessarily a valid one.
- An evaluation of Sakana's AI Scientist (arXiv 2502.14297) found 5 of 12
  experiments failed from coding errors, with hallucinated numbers.
- At NeurIPS 2025, at least 100 hallucinated citations were found in about
  51 to 53 accepted papers (vendor figures, each flag confirmed by a
  person).

None of these studies measures cribrate. The first two support its central
rule: tools give verdicts, models do not.

## What cribrate does

Machines run the checks that tools can decide. AI may *prepare* a check
(write the test, the witness, the reference implementation) but never
gives a verdict. The expert sees only what is left, and signs.

1. **Cold start** (v0.2a, being built): `cribrate scan report.md --against
   runs/` says, for each result-like number in a report, whether a
   matching value exists in the run artifacts, whether the match is
   ambiguous, stale or only near, or whether nothing matches. No setup;
   nothing is written.
2. **Capture** (v0.2a, planned): assistants record claims through MCP, a
   CLI with JSON, or a fenced block in a report, instead of hand-written
   YAML.
3. **Sift and return** (v0.2a, planned): deterministic checks decide what
   they can. What an assistant can fix goes back to it as a task, not to
   the human.
4. **Hand over** (partly built in v0.1.1): the questions that remain, each
   tied to the exact lines at issue, in one queue; a one-page brief saying
   what machines established, what the person decided and what nothing
   established; a signature bound to that content and checkable offline.

v0.1.1 already has ten check types (Lean kernel, test commands with
mutation, re-run, recomputed values, pre-registered rules, commit order,
differential implementations, citations, quotations, reading), tests of
those checks, the question queue, and SSH-signed records.

## What it does not do

- Judge whether a claim is true, new, important, or the right claim.
- Establish validity (the right metric, no leakage, a fair baseline). Its
  checks mostly establish provenance and consistency; the brief says which
  validity questions nobody checked.
- Use model reviewers whose output counts as evidence.
- Give a single score, badge or "verified" mark.
- Sandbox untrusted code, or protect against software on the signer's own
  machine.

## How it differs from related work

No single part is new, and no novelty is claimed for any part. Seven
pieces of 2026 work are close (design-v2, section 1a): the human-in-the-loop
framework of arXiv 2611.13042, Study Contracts (2610.11754), K-Veritas
(2605.08586), Google Science One's chain-of-evidence audit (2605.26340),
sciwrite-lint (2604.08501), ReAgent (2609.22111), and the claim-level
auditability proposal of 2602.13855. Several are ahead of cribrate: they
have published results, and some cover ground cribrate leaves to a person,
such as computer algebra and method-code alignment.

What none of the surveyed work combines:

1. tests of the checks themselves (mutation, rescaling, differential
   coverage), outside Lean proof checkers;
2. a queue of residual questions for the named responsible person, across
   projects;
3. signatures bound to content, on a brief that states what nothing
   established;
4. no model verdicts and no score;
5. delivery to any assistant, not tied to the platform that produced the
   work.

Whether that combination costs the expert less than reading, and catches
more than an LLM verifier, is a claim still to be tested.

## Roadmap

- **v0.2a** (now): zero-setup `scan`; specified encoding and digests, with
  CI on Windows, macOS and Linux; capture; `trace` with provenance grades;
  an inbox across projects; tasks to agents; an MCP server; installation
  into Claude Code and Codex; a store outside the repository; the pilot
  study tool.
- **v0.2b**: execution approval, importers (DVC, MLflow, W&B), more
  assistants, LaTeX scan, hardware-backed keys, a verifier in a second
  language; then the record format (schema 2) is frozen.
- **v0.3**, only if the pilot supports it: checks for research code, a
  plugin protocol for new check types, Lean statement reading.
- **1.0**: a second implementation of the spec, one external check plugin,
  one outside group's published use, and six months of format stability.

The public checklist is [ROADMAP.md](../../ROADMAP.md).

## How success is measured

The central claim is a measured one, and nothing has been measured yet
(design-v2, section 10). Every number will be published with its count and
an exact confidence interval, including unflattering ones.

- **Headline**: recall of planted errors per error class, with and without
  the tool, including validity errors the tool cannot detect.
- **Primary saving**: expert minutes per report and per signed claim.
- **Guard metrics**: errors found after signing; the fraction of questions
  the expert answers "matters"; scan precision. If any gets worse, the
  saving is not real.
- **Comparison**: an arm with an LLM verifier on the same corpus.

The thesis is wrong if the tool's green provenance makes validity errors
*more* likely to be accepted, if capture costs more than the reading it
saves, or if question precision stays below about one in three.

## Status and sustainability

Pre-1.0 and used by its author on three real claims. MIT licensed. The
realistic path is an open standard supported by public and philanthropic
funding (design-v2, section 11, scenario B). No funding has been received.
See [docs/funding.md](../funding.md) and [GOVERNANCE.md](../../GOVERNANCE.md).
