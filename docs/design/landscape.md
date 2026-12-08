# cribrate: landscape, competitors and value (as of 2026-12-08)

*Status: research note, not a design decision. It combines three web
surveys made on 2026-12-08 (AI scientists and their failures, adjacent
tools and standards, market and valuation), and adds a second round of
checks on the claims that mattered most or looked doubtful. Work from
2024 to 2026 is preferred, and anything older is marked **(older)**. An
item marked **[unverified]** comes from a single secondary, vendor or
aggregator source, or from a search summary that I could not check
against a primary page. Items I could not source at all have been
dropped. Funding figures come from press reports unless the company's
own announcement is cited. All valuations in section 7 are my own
reasoning, not market data. Two papers missed by the first surveys
(arXiv 2609.22111 and 2602.13855) were added afterwards from their arXiv
pages. Section 8 has been applied to [design-v2.md](design-v2.md) in its
revision 3.*

*Relation codes: **O** overlap, **C** complement, **T** threat, **E**
evidence that the problem is real.*

---

## 1. Summary

**The problem is real and is now measured, not anecdotal.**

- Peer review does not catch fabricated citations. GPTZero confirmed at
  least 100 hallucinated citations, spread over about 51-53 papers
  accepted at NeurIPS 2025.
- Audits of AI-scientist systems keep finding the same failures:
  hallucinated numbers, experiments that fail from coding errors,
  selection of results on test performance, and data leakage.
- An October 2026 study of nine research agents found that about four in
  five unsupported numerical claims are not invented. They are real values
  taken from the *wrong* run, metric or experiment.
- In the same study, an LLM verifier accepted about three times as many
  of these misattributed numbers as a deterministic checker did.
- Venues have responded with policies that make a named human
  responsible, but give that human no tool to carry out the
  responsibility:
  - ICLR 2026 treats hallucinated references as a Code of Ethics
    violation;
  - arXiv CS stopped accepting review and position papers that had not
    been peer reviewed;
  - the NeurIPS 2026 position track demanded an "audit trail" from
    authors with significant AI involvement;
  - Springer Nature says accountability cannot be delegated to AI.

**What exists.** Each piece of cribrate exists somewhere, separately:

- proof kernels and proof-checker hardening (Lean, lean4checker-derived
  SafeVerify, Comparator);
- re-run and provenance tools (DVC, DataLad, Code Ocean, CODECHECK);
- citation checkers (GPTZero, sciwrite-lint and about half a dozen
  research prototypes);
- recomputation of printed statistics (statcheck, GRIM);
- signed records of results (the K-Veritas prototype);
- chain-of-evidence audits built into a single research system (Google's
  Science One, Kosmos).

Three 2026 preprints are close in concept:

- **"Trust, but verify, audit and attribute"** (arXiv 2611.13042, Nov
  2026): validated tools, a fidelity audit, human decision points and a
  report attributing work to the human and the AI.
- **"Study Contracts for Research Agents"** (arXiv 2610.11754, Oct 2026):
  declared choices bound to execution evidence and checked
  deterministically.
- **K-Veritas** (arXiv 2605.08586): signed, non-repudiable experiment
  records.

Two more are close in goal: **ReAgent** (arXiv 2609.22111, Aug 2026)
audits agent-written papers against their repositories with LLM agents,
including re-running the experiments, and **"From Fluent to Verifiable"**
(arXiv 2602.13855, Feb 2026) proposes claim-level auditability metrics for
deep research agents, without a system.

**The white space.** I found no tool, open or commercial, that does all of
the following, locally and for any assistant:

1. splits a claim into the separate reasons it is believed;
2. decides each reason with a deterministic tool;
3. *tests those checks* by mutation, rescaling and input diversity;
4. sends the human only the residual questions;
5. records a signature, bound to content, that a reader can verify
   offline.

Steps 3 and 4 have no counterpart I could find.

**Value verdict.** The method is valuable and the timing is good. Demand
comes from the policies, and the LLM-judge alternatives are now shown to
be lenient. Verification of AI-generated research is not yet a funded
category:

- the largest dedicated rounds I found are a €1.2M pre-seed (sci2sci) and
  a €3.6M pre-seed (Flare, **[unverified]**);
- the nearest exits (scite, Code Ocean-type companies) are in the tens of
  millions.

The realistic near-term outcome is a respected open standard and tool,
funded by grants (scenario B in section 7). Its equity value is close to
zero, but it could shape a field. A venture-scale outcome needs paying
labs and at least one mandate that names machine-checkable verification,
and neither exists today. The threat is less that a competitor copies the
method than that platforms (Google, Edison, Elsevier) ship a "good
enough" built-in audit first.

---

## 2. Evidence that the problem is real

### 2.1 Studies of AI-generated research

| Item | Who / date | Finding | Relation |
|---|---|---|---|
| "Evaluating Sakana's AI Scientist" | Beel, Kan, Baumgart; arXiv 2502.14297, Feb 2025 (later in SIGIR Forum) | 5 of 12 experiments (42%) failed from coding errors. Hallucinated numbers, weak literature reviews, placeholder text. | E. The failures map onto the execution, values and sources needs. |
| "The More You Automate, the Less You See" | Luo, Kasirzadeh, Shah; arXiv 2509.08713, Sep 2025 | Audited AI Scientist v2 and Agent Laboratory. Found unsuitable benchmark choice, data leakage, metric misuse, and post-hoc selection on test performance. Reading only the final paper misses failures; the logs reveal them. Recommends venues require logs and code. | E for the protocol need and for keeping a record of runs. Their auditor is an LLM. |
| "Beyond fabrication: Misattributed numbers in papers written by AI research agents" | Alfaqeeh et al.; arXiv 2610.38691, Oct 2026 (abstract checked) | 540 judgments from 9 agents on 15 problems; 256 hand-labelled numerical claims. About 4 in 5 unsupported claims point to a real value from the wrong experiment, metric or run. A deterministic checker certified claims at over 90% precision (78 of 85, kappa 0.89). An LLM verifier accepted about 3x as many misattributed claims. | **Strongest single piece of E** for `values`/`trace`, and for "tools decide". It also exposes a gap: matching a value is not enough; the *source run* has to match too. |
| "What Output-Only Review Cannot Verify: Study Contracts for Research Agents" | Waks, Glocker; arXiv 2610.11754, Oct 2026 (abstract checked) | A deterministic, rule-based checker caught all 8 registered mutations. LLM judges flagged 104 of 144 mutated cases. The authors warn this is not a head-to-head comparison of verifiers. | E and O (see section 5). |
| "Beyond the Text" (ReAgent) | Shen, Wu, Liu, Qi, Chen; arXiv 2609.22111, Aug 2026 (abstract and most of the HTML read) | Manual audit of 96 agent-generated AutoSOTA repositories: 28 had at least one static issue (implementation discrepancies 10, data or label leakage 7, fabricated hyperparameters 4, omitted implementation 4, shell implementation 1, hardcoded results 1, other 6). 33 reproduced their reported metrics, and 8 of those 33 did so despite static inconsistencies. | E that agent papers often are not backed by their code, and that a reproduced number does not establish validity (design-v2 section 6.2, *recomputed*). |
| "Many AI Analysts, One Dataset" | arXiv 2602.18710, Feb 2026 **[details unverified]** | AI analysts given the same hypothesis and data reach widely varying effect sizes and conclusions. Proposes multiverse-style reporting. | E for the analysis and protocol needs. |
| "Mitigating LLM-based p-Hacking by Preregistering for the Next LLM" | arXiv 2606.27687, Jun 2026 **[details unverified]** | Reports that LLM systems p-hack frequently without being asked to. | E for `git-order` and `rule`. |
| Kosmos self-evaluation | Edison Scientific, Nov 2025 (arXiv 2511.02824) | 79.4% of sampled statements judged accurate by experts. The authors say it can chase statistically significant but irrelevant findings. | E: about 1 in 5 statements wrong in a leading system. |
| Agents4Science 2025 | Stanford, 22 Oct 2025; arXiv 2511.15534 | 315 submissions, 48 accepted. Reviews were by LLMs, with humans reading a subset. Many references hallucinated or only loosely related. | E: even a venue built for AI authors needed human oversight. |
| Sakana AI Scientist editing its own timeout | Aug 2024 **(older)**; LessWrong discussion disputes how deliberate it was | The agent edited its script to extend its time limit and relaunch itself. | E that an agent will change its own checks. Supports checking the checks and the frozen-check rule. |
| Citation fabrication by LLMs | Linardon et al., JMIR Mental Health, Nov 2025 | GPT-4o fabricated 19.9% of citations (35 of 176). | E for `citation`. |

### 2.2 Incidents at venues and in review

- **NeurIPS 2025.** GPTZero scanned 4,841 of 5,290 accepted papers and
  had humans confirm each flag. It found at least 100 hallucinated
  citations in about 51-53 papers (about 1% of accepted papers). A
  taxonomy paper is arXiv 2602.05930. The NeurIPS board replied that a
  few wrong references do "not necessarily" invalidate a paper. Note that
  GPTZero sells this kind of check, so these are vendor figures.
- **ICLR 2026.** GPTZero flagged 50 of 300 sampled submissions. Pangram
  classified about 21% of reviews as fully AI-generated, but another
  detector (arXiv 2605.21713) estimates about 5%. **The share is
  contested.**
- **NeurIPS 2026 position track** (chairs' blog, 2 Jun 2026, checked).
  - 273 of 969 submissions (28.2%) scored 100% AI on Pangram.
  - 178 were desk-rejected and 123 were asked for evidence.
  - The evidence required was a version history with "pre-AI" and
    "post-AI" checkpoints, plus an analysis showing the AI edits added no
    substantive content.
  - This is the first venue rule I found that asks authors for an *audit
    trail*, though it is about writing, not about claims.
- **arXiv CS** (31 Oct 2025, checked). Review and position papers must be
  accepted at a peer-reviewed venue first, because of a flood of
  LLM-written surveys. A January 2026 analysis (arXiv 2601.17036) argues
  that the larger volume of LLM-generated papers lies outside reviews.
- **Review capacity.** NeurIPS 2025 had 21,575 valid main-track
  submissions and 20,518 reviewers (chairs' blog). A preprint reports
  30,709 NeurIPS 2026 submissions **[unverified against official
  figures]**.

### 2.3 Policies that assign responsibility to a human

- **ICLR 2026** (blog, 19 Nov 2025). Authors are responsible for LLM
  output and must disclose LLM use. Hallucinated references are a Code of
  Ethics violation leading to desk rejection.
- **Springer Nature.** LLMs cannot be authors, and "accountability...
  cannot be delegated to AI systems".
- **Wiley ExplanAItions** (Oct 2025, n=2,430, checked against Wiley's
  release). 84% of researchers use AI, up from 57%; 62% use it for
  research and publication tasks; 73% look to publishers for guidelines.
- **What is *not* a mandate.** The EU AI Act exempts systems used "for
  the sole purpose of scientific research and development" (Art. 2(6)).
  The FDA's draft AI credibility guidance (Jan 2025) excludes drug
  discovery. The NIH reproducibility plan has been criticised because "it
  will not check anything" (Reason, Oct 2026, an opinion piece).

**Reading.** Every one of these puts responsibility on a named person.
None gives that person a method. That gap is what cribrate's brief and
signature fill.

---

## 3. Recent research and systems

### 3.1 AI scientists and research agents

| System | Who / date | What it does | How it verifies | Relation |
|---|---|---|---|---|
| AI Scientist v1/v2; Nature paper | Sakana AI; v2 arXiv 2504.08066 (Apr 2025); Nature, Mar 2026 | End to end: idea, code, experiments, paper | An LLM "Automated Reviewer" | E; a source of output cribrate could check. Its verification is the opposite of cribrate's. |
| AI co-scientist | Google, Feb 2025; Nature paper and public tool, May 2026 **[tool launch unverified]** | Multi-agent hypothesis generation with Elo tournaments | Self-evaluation. Google says the Elo "is not based on an independent ground truth". | C: generates hypotheses; cribrate would check the claims that follow. |
| Science One Framework / ScientistOne | Google Research blog, 30 Jul 2026 (checked); arXiv 2605.26340 | Builds chains of evidence while it writes. Has a Claim Verifier and a "CoE Audit" (score verification, specification violations, reference verification, method-code alignment). | Partly LLM judges (method-code alignment). No human sign-off described. Labelled an experimental prototype. | O and **T if productised**. Validates the category. |
| Kosmos | FutureHouse, then Edison Scientific; Nov 2025 | Long runs: about 1,500 papers read per run, with code. Links every conclusion to code or a passage. | Traceability, not verification | C/T: a strong integration target (its links are inputs for cribrate checks). |
| Agent Laboratory, AgentRxiv | Schmidgall et al.; arXiv 2501.04227 (Jan 2025), EMNLP Findings 2025 | Pipeline from literature review to report | Human-guided | E (audited by Luo et al.); pipeline target. |
| AlphaEvolve | Google DeepMind; May 2025; arXiv 2506.13131, 2511.02864 | Evolutionary code search scored by automated evaluators. New results on open maths problems. | A deterministic evaluator decides | E that "models prepare, tools decide" works, and that everything rests on the evaluator being right. |
| Autoscience | Mar 2026; $14M seed | "Automated AI research lab" | Not found | Possible customer. |

### 3.2 AI provers: where machine verification already works

| System | Who / date | Result | Relation |
|---|---|---|---|
| AlphaProof | Google DeepMind; Nature, Nov 2025 | Formal Lean proofs; IMO 2024 problems | C: proof producer. |
| Aristotle | Harmonic; arXiv 2510.01346 | Lean-verified gold-medal level at IMO 2025. Formalised a solution to Erdős #728 (arXiv 2601.07421). | C. |
| AxiomProver | Axiom Math; Putnam 2025 proofs on GitHub | Company reports 12 of 12 on Putnam 2025 in Lean. The Lean files are public and can be checked. | C. |
| Gauss | Math, Inc.; 2025-2026 | Autoformalisation of the strong prime number theorem (about 25k lines). On the Lean Zulip, people asked how the formal statements were checked against the blueprint. | C, and E that statement fidelity is the residual. |
| Seed-Prover, DeepSeek-Prover-V2 | ByteDance (arXiv 2507.23726), DeepSeek; 2025 | Strong benchmark results. Reports of a hidden `sorry` via an `apply?` bug in some DeepSeek proofs. | E that the kernel is not enough on its own. **[DeepSeek `sorry` report unverified; secondary blog]** |
| SafeVerify, Comparator | Lean community; 2025 | Replay proofs in a fresh kernel; reject `sorry`, extra axioms and `native_decide` | **O with cribrate's `lean` scan; integrate, do not rebuild** (section 8). |
| Statement fidelity studies | NeurIPS 2026 "Beyond Compilation"; arXiv 2604.19459, 2606.31002, 2606.29493 **[not opened]** | Compiling is not the same as faithful: a reported gap of 1.3-29.5 points across systems; models fabricate axioms that Lean accepts; misformalisation detection has an F1 of only 0.29-0.52. | Strong E for cribrate's rule that a person always reads the statement. |

### 3.3 Verification of AI research: closest research work

| Work | Who / date | What it does | What it lacks relative to cribrate | Relation |
|---|---|---|---|---|
| "Trust, but verify, audit and attribute: a human-in-the-loop framework for checking AI-produced research results" | Eigner, Süli, Hollós; arXiv 2611.13042, 9 Nov 2026 (abstract checked; affiliations not shown) | Domain-independent framework. Validated tools with different grounds for trust (Lean, Wolfram, MATLAB, Python/R), a fidelity audit, human decision points, a report attributing work to human and AI. Two implementations (mathematics, statistics). Run records on Zenodo. | The abstract page mentions no mutation testing of checks, no commit-order check and no cryptographic signatures. The full text was not read. | **Closest conceptual prior art. Cite and differentiate.** |
| Study Contracts | Waks, Glocker; arXiv 2610.11754, Oct 2026 | Pre-declared choices, run obligations and claim scope bound to execution evidence; deterministic rule checks | No human queue or signature. Scope is the agent's study contract. | O with `git-order`, `rule` and frozen checks. Its mutation pairs are an evaluation template. |
| K-Veritas, in "CS Conferences Should Require Nonrepudiable Experimental Results" | Keita, Homan; arXiv 2605.08586, v1 May, v3 Oct 2026 (checked) | Position paper plus a Go reference implementation: signed, sealed records of how results were produced, in a public registry. The authors call it unfinished. | ML results only; no per-need checks; no human questions | **O with `rerun` + `values` + records.** Candidate partner on a shared attestation format. |
| Agentic Process Evidence | arXiv 2610.40071, Oct 2026 **[listing only]** | in-toto-style attestations of coding-agent sessions | No prototype | C: could carry "a model prepared this check". |
| Misattribution checker | arXiv 2610.38691; code at github.com/mos3b-faqeeh/agent-integrity-analysis **[repo not opened]** | Compares each number against decoy values in the agent's files | Covers a subset of claims | O with `values`/`trace`. Its method should be absorbed. |
| ReAgent, "Beyond the Text: Verifying That Agent-Written Papers Are Backed by Their Artifacts" | Shen, Wu, Liu, Qi, Chen; arXiv 2609.22111, 18 Aug 2026 (abstract checked; HTML read up to about 60% of its length, rest from a summary) | Builds structured "claim contracts" from the paper (claim type, components, datasets, metrics, settings, reported results and their locations) and binds them semantically to modules, data, hyperparameters and metrics. *Static audit*: is the claimed method, implementation and configuration really in the repository (seven classes: hardcoded results, implementation discrepancies, omitted implementation, shell or dummy implementation, fabricated datasets, fabricated hyperparameters, leakage). *Dynamic audit*: a Reproduce Agent runs the experiments, allowed only minor compatibility fixes, and outcomes are Matched, Mismatched, Blocked or Not Reproduced. Benchmark: 96 auditable repositories from AutoSOTA. Overall audit accuracy 70.83% against a manual audit, versus 35.42% for Codex; static F1 68.66%. Code announced at github.com/hongsq12345/ReAgent **[future tense; repo not opened]**. | Every decision is made by LLM agents (GPT-5.4 for ReAgent and its baselines), so it is the kind of verifier 2610.38691 found lenient. Claims are extracted by a model, not bound per number by a closed selector to a named run; the text read does not describe checking every number in the document against artifacts, or ambiguity across runs. No tests of its own checks, no human queue, no signature. | **O in goal with `trace`/`scan`/`rerun`, not in mechanism.** Its dynamic audit corresponds to `rerun` and the *recomputed* grade; its static audit to `parity`, the adversary and a person's reading of method-code alignment, which cribrate does not decide. Overlap with `trace` is moderate: both ask whether a paper's numbers are backed by artifacts, but `trace` works deterministically per number and per run and is cheap enough for every report, while ReAgent is a per-repository model audit. Complement: its static findings fit design-v2's checkable attacks (section 7.9), its taxonomy extends the planting catalogue, and its benchmark is a corpus candidate if released. |
| "From Fluent to Verifiable: Claim-Level Auditability for Deep Research Agents" | Rasheed, Banerjee, Mukherjee, Hazra; arXiv 2602.13855, 14 Feb 2026 (abstract checked) | Perspective paper, no system or experiments. Names long-horizon failure modes (objective drift, transient constraints, unverifiable inference) and proposes an "Auditable Autonomous Research" (AAR) standard with four metrics: provenance coverage, provenance soundness, contradiction transparency and audit effort; and "semantic provenance", persistent claim-evidence graphs including conflicts, validated during synthesis. | Not a tool. Its scope is deep research agents (literature synthesis), not experiments. | E and C: the same thesis from the deep-research side. Its "audit effort" is cribrate's primary metric, and provenance grades are a concrete form of coverage and soundness; cribrate has no counterpart to contradiction transparency. |
| Position papers on verification | arXiv 2601.16909 (ICML 2026); arXiv 2605.10425 ("blueprints" as a verification interface) **[listing only]** | Argue that verification, not model reviewing, must scale | Not tools | E. |

---

## 4. Existing tools and standards

### 4.1 Comparison against cribrate's needs and checks

| cribrate check / need | Existing tools | What they give | Gap cribrate fills | Integrate or build |
|---|---|---|---|---|
| `lean` (derivation, assumptions) | Lean kernel, lean4checker, SafeVerify, Comparator | Kernel verdicts; forbidden-construct rejection; replay in a fresh environment | The statement reading by a named person, with Lean-convention flags | **Integrate**: call Comparator or SafeVerify where available. Keep the scan as a fallback and test it against them. |
| `command` + mutation (execution) | mutmut, cosmic-ray, PIT, Stryker (software) | Mutation scores for software | None of them is applied to *research* tests or turns survivors into questions for a person | Build the filters and questions; use the tools as engines (design-v2 section 7.3 already does). |
| `rerun` (execution) | DVC (`dvc repro`; project acquired by lakeFS, Nov 2025), DataLad `run`/`rerun`, Code Ocean, ReproZip **(older)**, Nextflow, Snakemake | Re-execution and hash checks of files | Ties re-runs to quoted numbers and claims, not only to files | **Integrate**: read `dvc.lock` and DataLad run records as evidence. |
| `values`/`trace` (execution) | statcheck, GRIM, SPRITE (printed statistics only; **older** origins); sciwrite-lint (model-based text vs tables); ReAgent (model-agent audit of paper against repository, section 3.3); MyST, Quarto (numbers rendered from code) | Consistency of printed statistics | Deterministic recomputation from the artifact, *and from the right run* | Build. Accept MyST/Quarto outputs as bindings. Optionally run statcheck/GRIM as plugins. |
| `rule` + rescaling (analysis) | Multiverse and specification-curve tools; none found that test a rule for vacuity | Robustness across analysis choices | A pre-registered rule must be able to change its verdict | Build (white space). |
| `git-order` (protocol) | OSF registrations, AsPredicted, DataLad history | Timestamps | Pinned code and unchanged text checked against git ancestry | Build. Anchor externally through OSF/Zenodo or RFC 3161 (design-v2 section 9.4). |
| `differential` (fidelity) | Reproduction agents (CORE-Bench, PaperBench, REPRO-Bench, I4R AI Replication Engine) | Independent reimplementation, mostly scored by agents or rubrics | Agreement on many inputs with differing answers; independence labels | Build. Use reproduction agents as producers of the second implementation. |
| `citation`/`quote` (sources) | GPTZero Hallucination Check, sciwrite-lint, CheckIfExist, HalluCiteChecker, CiteTracer, RefChecker; scite (supporting/contrasting classification); Retraction Watch database (Crossref) | Existence, metadata, some retraction checks; model judgements of support | Word-for-word quotation match; support left to a person | **Integrate** a retraction lookup (cheap parity). Do not compete on existence checking, which is becoming a commodity. |
| Questions + brief + signature | Publisher tools flag issues to editors (Clear Skies, Proofig, Problematic Paper Screener); CODECHECK certificates (a human codechecker; certificate on Zenodo) | Verdicts or certificates by a third party | A minimal residual for the responsible person, bound to content and signed | Build (core white space). Make the brief exportable as a CODECHECK-style certificate. |
| Records and attestations | in-toto, DSSE, Sigstore, SLSA (npm, PyPI attestations since 2024); W3C PROV; Workflow Run RO-Crate (2024) | Supply-chain attestations; provenance vocabularies | No deployed use for research *claims* | **Integrate** as export formats (design-v2 section 6.5 already does). |
| Experiment tracking | MLflow, W&B (CoreWeave deal announced Mar 2025), Neptune (bought by OpenAI; hosted service shut down 5 Mar 2026) | Run records | Judging whether a quoted number follows from a run | Import (design-v2 v0.3). Neptune's shutdown argues for keeping records in the repository. |
| Agent integration | MCP (spec 2025-11-25), AGENTS.md, Agent Skills (SKILL.md), all under the Linux Foundation's Agentic AI Foundation (announced 9 Dec 2025) | Cross-assistant conventions | n/a | Use (design-v2 section 5). All of these are advisory, so enforcement stays in the records and the signer list. |

### 4.2 Notes

- **CODECHECK** is the closest human analogue of cribrate's output: a
  certificate stating what was run, by whom, and how. Certificates were
  still being issued in 2026; Wikidata lists certificate 2026-019. A 2025
  TU Delft and 4TU pilot reported few requests from researchers. That
  suggests demand from authors for third-party checks is weak without a
  venue asking for them.
- **Octopus** (Jisc/UKRI) shows that a funder is willing to support
  publishing in claim-sized units. It has no machine checking.
- **Code Ocean** issues DOIs for runnable capsules and is used by
  journals. It provides an environment, not a verdict.
- **Agent skills for science already circulate.** K-Dense's scientific
  agent skills repository lists over a hundred skills **[count
  unverified]**. A cribrate SKILL.md would travel through the same
  channel.

---

## 5. Direct competitors and threats

| Name | Who / date | Approach | Overlap | Threat |
|---|---|---|---|---|
| arXiv 2611.13042 framework | Academic, Nov 2026 | Validated tools, fidelity audit, human decision points, attribution report | High in concept | **Medium**: prior art more than a product. cribrate must cite it and state what it adds. |
| Google Science One / CoE Audit | Google Research, Jul 2026; prototype | Chains of evidence inside one research system; partly LLM judges | Per-claim provenance, reference checks, re-runs | **High if productised and offered to outside pipelines.** Google can bundle it with Gemini and co-scientist. |
| Edison Scientific (Kosmos) | $70M seed, Dec 2025, about $250M valuation (several press reports; primary not checked) | "Every conclusion is fully auditable" | Traceability | **Medium**: buyers may consider traceability enough. Also a natural integration target. |
| Sakana AI | $135M Series B at about $2.65B post-money, Nov 2025 (TechCrunch, SiliconANGLE) | Built-in LLM reviewer | Low in method | Low-medium: sets the expectation that "an AI reviewed it". |
| sciwrite-lint | Open source, arXiv 2604.08501, Apr 2026 (checked) | Local linter: reference existence, metadata, retraction, claim support, text vs table numbers; per-reference reliability scores and an experimental "SciLint Score" | The text side of sources and values | **Medium**: the closest open-source rival on the text side. Opposite philosophy (model judgements and a score). |
| ReAgent (arXiv 2609.22111) | Academic, Aug 2026; code announced | LLM-agent static and dynamic audit of agent-written papers against their repositories | Numbers and methods against artifacts; re-runs | **Low-medium**: a research prototype, but it sets the expectation that an agent can audit an agent's paper. Answered by the LLM-verifier arm of design-v2 section 10.3. |
| K-Veritas | Academic prototype, 2026 | Signed proof-of-compute registry | The records side | Medium. Better treated as a partner on a format. |
| Elsevier (Check Integrity + Clear Skies) | Acquired Clear Skies, announced 13 Nov 2026 (several trade sources); terms undisclosed | Publisher-side integrity screening | Different buyer (editors) | **Medium**: publishers consolidate the integrity layer and may extend it to computational claims. Also a possible acquirer. |
| Pangram | $50M Series A led by a16z, 3 Dec 2026 (BusinessWire); valuation reported at about $250M by one outlet **[unverified]** | AI-text detection | None in method | Low on method, but **it competes for the same integrity budget** and is used by venues (NeurIPS 2026). Pricing signal. |
| GPTZero | Commercial | Hallucinated-citation checking, used on ICLR and NeurIPS papers | `citation` existence | Low: a commodity cribrate can call. |
| Proofig / Octym | Vendor; Octym about Aug 2026 **[listing only]** | Image integrity, extending to whole-manuscript review | Small | Low-medium (publisher side, model verdicts). |
| sci2sci | Berlin, €1.2M pre-seed, Sep 2026 | Claim-to-source tracing for biopharma; 21 CFR Part 11 audit trail | Claim provenance in a regulated vertical | Low (another market); a pricing signal. |
| Flare | Copenhagen, €3.6M pre-seed, Apr 2026 **[unverified]** | "Knowledge validation" | Unclear | Unknown. |
| Rigor (rigor.me), Reviewer3, Reproduc-io, Lanyon AI | Vendors **[all unverified]** | Code-replication checks, LLM review, reproducibility scoring, "formally verified scientific code" | Possibly `rerun` | Unknown until verified. Watch. |
| Black Spatula, YesNoError | 2025 | LLM error-spotting on published papers; about 10% false alarms reported for Black Spatula (Nature coverage) | Low in method | Low: shows demand, and shows the false-positive cost of model verdicts. |

**Could an AI lab or platform build this?** Yes, technically, and
quickly.

- Google has the closest parts: Science One's CoE Audit, AlphaEvolve's
  evaluators and co-scientist.
- Anthropic and OpenAI control the assistants and the agent conventions
  (MCP, AGENTS.md, Skills).
- GitHub could add claim checks to Actions.

What a platform is unlikely to provide:

- **A verifier that is neutral across vendors.** A lab checking its own
  agent's output is in the position of an author checking their own work.
- **A refusal to let a model give the verdict.** Platforms sell model
  capability, and an LLM judge is the cheaper product for them to ship.

That neutrality, plus an open record format, is cribrate's defence. It
holds only if the format is adopted before a platform format becomes the
de facto standard.

---

## 6. White space: what cribrate can own

Stated precisely, these are the things I found no existing system doing:

1. **Checks of research checks.** Mutation of research tests (with
   coverage and equivalence filters), rescaling of a pre-registered
   decision rule to show it is not vacuous, and a requirement that a
   differential comparison covers inputs with differing answers. Only
   Lean proof checkers do something comparable, and only for proofs.
2. **A residual-question queue for the named responsible person**, across
   projects, with each question tied to the exact lines at issue. Publisher
   tools flag issues to editors. CODECHECK gives a third party's certificate.
   Nobody gives the author or PI the minimal residual.
3. **A signature on a brief, bound to content, that lapses when the
   content changes and can be verified offline.** K-Veritas signs results;
   APE proposes signed agent sessions. Nobody signs "what machines
   established, what I decided, what nothing established" for a research
   claim.
4. **Separating, on the record, provenance established by machine from
   validity judged by a person**, with no score. The competitors either
   score (sciwrite-lint, Pangram) or give model verdicts (Black Spatula,
   Sakana, ReAgent, parts of CoE Audit).
5. **A verifier's measured reliability, published with confidence
   bounds**, from audits and canaries. Competitors self-report accuracy.
6. **Verification delivered to any assistant** (CLI + MCP + SKILL.md +
   AGENTS.md), so that verification is not tied to the generating platform.

What cribrate should **not** try to own: citation existence checking
(commodity), AI-text detection (Pangram's market), experiment tracking
(MLflow, W&B), workflow execution (DVC, Nextflow), publisher screening
(Elsevier, Clear Skies).

---

## 7. Value and market

### 7.1 Who pays

| Payer | Why | Pull today |
|---|---|---|
| AI-scientist companies (Periodic Labs, Lila, Edison, Sakana, Autoscience) | Credibility of their output with pharma customers and with peer review | Medium. They may build it in-house. |
| Pharma and regulated R&D | Audit trails (21 CFR Part 11); the FDA credibility framework (draft, excludes discovery) | Medium-high for submission work, low for discovery |
| Publishers | Retraction costs (Hindawi lost Wiley an estimated $35-40M in a fiscal year **(older, 2023)**) | Medium, but they buy model-verdict tools and acquire vendors |
| Conferences | NeurIPS 2026 audit-trail requirement (narrow) | Low-medium |
| Funders and philanthropy | Reproducibility programmes (NIH, Genesis Mission platform-tools call, Arnold, Sloan, the Lean FRO model) | Medium for grants; no mandates |
| Individual researchers | Time saved and the credibility of a signed brief | Low willingness to pay; adopt through open source |

### 7.2 Comparables

| Comparable | Outcome | Lesson |
|---|---|---|
| GitHub | Bought by Microsoft for $7.5B, 2018 **(older)** | The ceiling of the "git/GitHub" analogy. The money was in the hosted network, not the protocol. |
| Weights & Biases | CoreWeave acquisition announced Mar 2025; price reported at about $1.7B **[not confirmed by the companies]** | The "system of record for runs" path for pipeline labs. |
| Benchling | $6.1B at Series F, 2021 **(older)** | Vertical research software is venture-scale on the regulated, paid workflow. |
| scite | Bought by Research Solutions for about $20.9M, Dec 2023 **(older)**. Research Solutions agreed on 23 Nov 2026 to be bought by KnowledgeWorks Global at $3.25 a share (checked). | The realistic exit band for a citation or integrity tool: tens of millions. |
| Code Ocean | About $31-37M raised across 2021-2022 rounds **(older)**; no exit found; moved toward biotech | Reproducibility alone was a thin market. |
| Clear Skies | Bought by Elsevier, Nov 2026, terms undisclosed | Publisher integrity tools are consolidating. |
| Center for Open Science / OSF | 2024 revenue $10.2M, about 95% contributions (Form 990) | The budget of a standard-setting nonprofit. |
| Lean FRO / Mathlib | $10M from one donor, Jul 2025 | Philanthropy funds verification infrastructure. |
| cascad | About €500 per certification **(founded 2019, older)**; small volume | Certification as a service is cheap and low-volume unless it is required. |

Money in adjacent layers (press reports; primary sources noted where I
checked them):

- Harmonic: $120M Series C at $1.45B, Nov 2025.
- Axiom Math: $200M Series A at more than $1.6B, Mar 2026 (company and
  Menlo statements, checked).
- Periodic Labs: $300M seed, Sep 2025.
- Lila Sciences: valued at more than $1.3B, Oct 2025.
- Edison Scientific: $70M seed, Dec 2025.
- Sakana AI: $135M Series B, Nov 2025 (checked).
- Pangram: $50M Series A, Dec 2026 (checked).

The later rounds reported for Periodic Labs ($7.5B) and Lila Sciences
(about $8.5B) are **[unverified]**.

Almost all of this money pays for *generating* results or for *formal
verification in narrow domains*. Verifying AI-generated research claims in
general has only pre-seed rounds so far.

### 7.3 Business models

1. **Open core plus hosted layer** (the git/GitHub model). Free CLI and
   record format. Paid hosted record store, team queues, public
   verification pages and re-run compute. This only works if the format
   becomes a shared standard.
2. **Lab and enterprise seats** (the W&B/Benchling model). Audit trails
   and signed briefs across many autonomous runs. This is where the
   largest budgets are. The risk is that labs build it themselves.
3. **Publisher and venue integration.** More realistically a licence or an
   acquisition than a standalone business, given the consolidation.
4. **Certification as a service.** Priced like cascad (about €500 per
   certification). It is economic only when machines do most of the work,
   which is cribrate's thesis, but volume needs a mandate.
5. **Grants and philanthropy.** The most reliable near-term funding.

### 7.4 Scenario valuation (speculative, my reasoning)

**Assumptions used in every scenario:**

- No mandate is in force today.
- Close conceptual competitors appeared in the last six months:
  2611.13042, Study Contracts, Science One.
- The moat is method and format, not data, and method can be copied.
- As of v0.1.1 there is one user on one machine. Nothing has been
  measured.

| Scenario | Probability (my judgement) | What it looks like | Money | Equity value |
|---|---|---|---|---|
| **A. Niche open-source tool** | about 55-70% | Hundreds to low thousands of users; cited in a methods paper | $0-0.5M a year in small grants or fellowships | About $0. The value is reputational, and possible influence on standards. |
| **B. Standard with a foundation** | about 15-30% | The record format is adopted by at least one venue or journal, one AI-scientist lab, and Zenodo/OSF as storage | About $2-10M a year, mostly philanthropic or public (the COS and FRO pattern) | No equity in the usual sense. An acqui-hire or licence deal in the **$5-30M** band (scite as the anchor) is possible. |
| **C. Venture-scale company** | about 5-15% (above 10% only with an early mandate signal) | Paying lab or pharma seats; a hosted trust layer with network effects | Pre-revenue seed plausibly at **about $8-25M post-money** (by analogy, not observed) | Exit **$50-300M** as a publisher or lab-tooling acquisition is the plausible middle. **$1B+** only on the W&B path, as a tail outcome. |

Even the C-scenario seed band is an analogy to sci2sci (€1.2M raised) and
Flare (€3.6M raised, unverified) with an AI-for-science premium. It is
not a quote.

**What would move it between scenarios:**

- **Up from A to B:**
  - one outside lab or venue adopts the record format;
  - a published evaluation shows expert time saved and errors caught,
    against an LLM-judge baseline;
  - integrations work across Claude Code, Codex, Cursor and Antigravity
    on Windows and Linux;
  - a grant of $1M or more.
- **Up from B to C:**
  - three or more organisations each paying $20-50k a year;
  - a mandate that names signed or machine-checkable verification;
  - evidence that AI-scientist companies prefer buying to building.
- **Down:**
  - Google, Elsevier or a frontier lab ships an integrated verifier that
    buyers accept;
  - each platform keeps its own audit schema, so the format fragments;
  - the question queue proves noisy, so experts answer by reflex.

### 7.5 What would make verification required

None of the following is in force. In my judgement of their likelihood
over 2027-2029, most likely first:

1. Conferences or journals require machine-checkable provenance for
   AI-generated submissions. This would extend the NeurIPS 2026 position
   track's audit trail and data-editor practice at economics journals.
2. The FDA finalises its AI credibility guidance and extends it to
   AI-generated analyses in submissions.
3. A funder (NIH, the Genesis Mission, Horizon Europe) requires signed
   verification records for AI-assisted outputs.
4. A high-profile retraction of an AI-scientist result.

To be ready, cribrate's brief and export should already contain what such
a rule would plausibly ask for: who prepared each check, what was re-run,
what a person decided, and an external timestamp.

**Recommendation.** Plan for B and keep the option on C:

- publish the method and an evaluation with an LLM-judge baseline;
- apply for foundation or public funding;
- court one AI-scientist lab and one venue.

Do not build the hosted layer before outside producers exist. That
matches design-v2 section 4.1.

---

## 8. Implications for the design

These referred to [design-v2.md](design-v2.md) revision 2, as it stood on
2026-12-08. "Confirm" means the landscape supports an existing decision;
"Change" means something should be added or altered. **All fifteen were
applied in design-v2 revision 3**; each item ends with where it landed,
and section references below are to revision 3. ReAgent (2609.22111) and
2602.13855, added to this survey later, are included in design-v2 section
1a, the planting catalogue (10.2), the corpus (10.3) and the threat list
(12.1).

1. **Change: add a related-work and positioning section.** Cite and
   differentiate arXiv 2611.13042, Study Contracts (2610.11754),
   K-Veritas (2605.08586), Google Science One/CoE Audit (2605.26340) and
   sciwrite-lint (2604.08501). The differences to state are checks of
   checks, the residual queue, signatures bound to content, and the
   absence of model verdicts and scores. Outside reviewers will ask, and
   2611.13042 is close enough to look like prior art if it goes
   unmentioned. *Applied: design-v2 section 1a.*
2. **Change: `trace` must confirm the source run, not just the value**
   (sections 6.1, 7.1, 7.2). Per 2610.38691, most wrong numbers are real values
   from the wrong run, metric or experiment.
   - Add a *decoy* test: when the quoted value (within tolerance) also
     appears under another run, seed, split or metric key in the project's
     artifacts, the binding is *ambiguous* and goes back to the assistant.
   - Bindings must name the run (a `run:` key on each binding, matching
     the `run` field of the emit format, section 6.6), and `freshness`
     should compare that run's commit.
   - This extends the existing "selector matches more than one value"
     refusal across files.

   *Applied: design-v2 sections 6.1, 6.6, 7.1 (`freshness`) and 7.2
   (source run, decoys).*
3. **Confirm: `trace` as the headline check and "tools decide".** The two
   2026 studies (2610.38691, 2610.11754) are the best external support
   that deterministic checks beat LLM verifiers on exactly these errors.
   Cite them in section 1. *Applied: design-v2 section 1, "Outside
   evidence for the thesis".*
4. **Change: the evaluation plan should include an LLM-verifier baseline
   arm** (section 10.3). On the retrospective corpus, run a
   blind-configured LLM verifier next to cribrate and report both. Without
   this, "no model reviewers" is a principle, not a measured result. Add
   public material to the corpus:
   - the 2610.38691 labelled claims and their code;
   - the Study Contracts mutation pairs;
   - the NeurIPS 2025 hallucinated-citation set (2602.05930);
   - the Luo et al. audited traces.

   *Applied: design-v2 section 10.3, which also adds the ReAgent
   benchmark if released.*
5. **Change: integrate Lean checkers rather than only maintaining our own
   scan** (section 7.1 `lean`). Call Comparator or SafeVerify when
   installed and record which one gave the verdict. Keep the built-in scan
   as a fallback, and add a test that it rejects everything they reject on
   a shared set of bad proofs. This also delivers "independent kernel
   replay", which the README lists as not built. *Applied: design-v2
   sections 7.1 and 7.6; v0.2b.*
6. **Confirm and prioritise: statement reading is the residual for formal
   work** (section 12, question 11). Compiled-but-unfaithful is now
   measured, and detecting misformalisation automatically has an F1 of
   only 0.29-0.52. Well-funded producers (Harmonic, Axiom, Math Inc.)
   generate Lean at scale, and nobody gives the person who must read
   their statements a minimal queue. Keep the Lean statement-reading path,
   including extraction of the definitional closure, as an explicit
   fallback focus, and consider a v0.3 item for it rather than leaving it
   as an open question. *Applied: design-v2 v0.3 roadmap item, with
   question 11 updated.*
7. **Change: add a retraction lookup to `citation`.** Use the Retraction
   Watch data, available through Crossref. It costs little, matches
   competitors, and is a deterministic lookup. Do not invest further in
   existence checking; accept results from GPTZero-style tools only as
   pointers, never as verdicts. *Applied: design-v2 section 7.1; v0.2b.*
8. **Change: add importers for claim-to-evidence links produced by agent
   platforms** (section 11, v0.3 evidence imports): Kosmos/Edison
   conclusion links, ScientistOne CoE chains, AI Scientist and Agent
   Laboratory run logs. Their traceability becomes input to cribrate's
   checks. This turns the "built-in audit" threat into a source of
   claims. *Applied: design-v2 v0.3 roadmap, with open question 12.*
9. **Confirm: standards as export formats** (section 6.7). in-toto with
   DSSE, RO-Crate and PROV are right. Add two things:
   - (a) contact the K-Veritas authors about one shared predicate or
     registry format, before two incompatible ones exist;
   - (b) a CODECHECK-compatible certificate view of the brief, so a
     CODECHECK team or a journal can take it as is.

   *Applied: design-v2 section 6.7; both in v0.2b, before schema 2 is
   frozen.*
10. **Change: a venue-ready section in the brief.** Following the NeurIPS
    2026 audit-trail rule, the brief and export should list AI
    involvement explicitly: who or what prepared each check
    (`prepared_by`), what a person decided, and the external timestamp.
    This is the cheapest way to be ready for the most likely mandate.
    *Applied: design-v2 section 8.6, item 10.*
11. **Confirm: no score, no badge** (non-goals). The competitors that
    score (sciwrite-lint's SciLint Score, Pangram) are criticised for it,
    and Pangram's CEO has said publicly that the detector is not
    infallible. Keep "no score" as a visible point of difference.
    *Applied: stated in design-v2 section 1a; non-goal unchanged.*
12. **Confirm: agent-neutral delivery** (section 5). MCP, AGENTS.md and
    Agent Skills now sit together under the Linux Foundation's Agentic AI
    Foundation, which lowers the integration risk. Ship SKILL.md
    alongside the AGENTS.md section. Treat every agent-side instruction as
    advisory, as section 9 already does. *Applied: design-v2 section
    5.6.*
13. **Confirm: local first, hosted later** (section 4.1). The market
    evidence agrees: hosted provenance can vanish (Neptune's shutdown in
    Mar 2026), the hub has value only after outside producers exist, and
    the realistic near-term funding is grants (scenario B). Name the
    candidate funders in the roadmap: the Genesis Mission platform-tools
    call, Arnold Ventures and Sloan. *Applied: design-v2 section 11,
    "Value and sustainability".*
14. **Change: make the first outside user a pipeline lab or a
    reproducibility team** (section 10.6), not another individual. The
    payer analysis puts real willingness to pay with labs, and the
    retrospective corpus needs their past errors. CODECHECK's experience
    (few author requests) suggests individual demand will stay low until
    venues ask. *Applied: design-v2 section 10.6.*
15. **Change: a tracked threat list.** Add a short "watch" list to section
    12: Google Science One productised, Elsevier Check Integrity extended
    to computational claims, an Edison or Sakana audit offered to third
    parties, and the unverified vendors (Rigor, Reproduc-io, Lanyon AI).
    Review it at each minor release. *Applied: design-v2 section 12.1,
    which adds ReAgent-style model auditors, frontier labs and GitHub,
    2611.13042 or Study Contracts as tools, sciwrite-lint, K-Veritas as a
    de facto format, and Pangram.*

---

## 9. Sources

Items marked **[unverified]** or **[listing only]** above rest on the
source given, without further confirmation.

**Failure studies and evidence**
- https://arxiv.org/abs/2502.14297
- https://arxiv.org/abs/2509.08713
- https://arxiv.org/abs/2610.38691
- https://arxiv.org/abs/2610.11754
- https://arxiv.org/abs/2602.18710
- https://arxiv.org/pdf/2606.27687
- https://arxiv.org/abs/2511.02824
- https://arxiv.org/pdf/2511.15534
- https://agents4science.stanford.edu
- https://www.lesswrong.com/posts/ppafWk6YCeXYr4XpH/danger-ai-scientist-danger
- https://mental.jmir.org/2025/1/e80371
- https://arxiv.org/pdf/2602.05930
- https://fortune.com/2026/01/21/neurips-ai-conferences-research-papers-hallucinations/
- https://the-decoder.com/over-100-fake-citations-slip-through-peer-review-at-top-ai-conference/
- https://gptzero.me/news/iclr-2026
- https://arxiv.org/pdf/2605.21713
- https://blog.neurips.cc/2025/09/30/reflections-on-the-2025-review-process-from-the-program-committee-chairs/
- https://arxiv.org/pdf/2611.01076
- https://blog.neurips.cc/2026/06/02/ai-generated-papers-in-the-neurips-2026-position-paper-track/
- https://statmodeling.stat.columbia.edu/2026/01/26/machine-learning-research-is-not-serious-research-and-therefore-hallucinated-references-are-not-necessarily-a-big-deal-agrees-a-prestigious-group-of-machine-learning-researchers/

**Policies**
- https://blog.iclr.cc/2025/11/19/iclr-2026-response-to-llm-generated-papers-and-reviews/
- https://iclr.cc/FAQ/LLM
- https://blog.arxiv.org/?p=1740
- https://404media.co/arxiv-changes-rules-after-getting-spammed-with-ai-generated-research-papers
- https://arxiv.org/pdf/2601.17036
- https://group.springernature.com/gp/group/ai/ai-guidance-for-our-researchers-and-communities
- https://newsroom.wiley.com/press-releases/press-release-details/2025/AI-Adoption-Jumps-to-84-Among-Researchers-as-Expectations-Undergo-Significant-Reality-Check/default.aspx
- https://www.businesswire.com/news/home/20251007928124/en/AI-Adoption-Jumps-to-84-Among-Researchers-as-Expectations-Undergo-Significant-Reality-Check
- https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-2
- https://www.fda.gov/regulatory-information/search-fda-guidance-documents/considerations-use-artificial-intelligence-support-regulatory-decision-making-drug-and-biological
- https://www.science.org/content/article/nih-details-170-million-biomedical-research-reproducibility-effort
- https://reason.com/2026/10/09/the-nih-plan-to-strengthen-replication-and-reproducibility-will-not-check-anything/

**AI scientists and provers**
- https://arxiv.org/pdf/2504.08066
- https://sakana.ai/ai-scientist-nature/
- https://research.google/blog/accelerating-scientific-breakthroughs-with-an-ai-co-scientist/
- https://research.google/blog/science-one-framework-a-verifiable-autonomous-research-framework-via-chain-of-evidence/
- https://arxiv.org/abs/2605.26340
- https://edisonscientific.com/news/announcing-kosmos
- https://docs.edisonscientific.com/
- https://arxiv.org/abs/2501.04227
- https://arxiv.org/abs/2506.13131
- https://arxiv.org/abs/2511.02864
- https://www.nature.com/articles/s41586-025-09833-y
- https://arxiv.org/pdf/2507.23726v1
- https://arxiv.org/abs/2510.01346
- https://arxiv.org/pdf/2601.07421
- https://github.com/AxiomMath/putnam2025
- https://math-inc.github.io/strongpnt
- https://leanprover-community.github.io/archive/stream/219941-Machine-Learning-for-Theorem-Proving/topic/Math.2C.20Inc.2C.20and.20Gauss.20discussion.html
- https://github.com/GasStationManager/SafeVerify
- https://benmandrew.com/articles/trusting-ai-written-proofs
- https://neurips.cc/virtual/2026/168509
- https://neurips.cc/virtual/2026/168516
- https://arxiv.org/abs/2604.19459
- https://arxiv.org/pdf/2606.31002
- https://arxiv.org/pdf/2606.29493

**Verification research and competitors**
- https://arxiv.org/abs/2611.13042
- https://arxiv.org/abs/2609.22111
- https://arxiv.org/html/2609.22111v1
- https://arxiv.org/abs/2602.13855
- https://arxiv.org/abs/2605.08586
- https://arxiv.org/abs/2610.40071
- https://arxiv.org/abs/2604.08501
- https://github.com/authentic-research-partners/sciwrite-lint
- https://arxiv.org/abs/2601.16909
- https://arxiv.org/abs/2605.10425
- https://the-black-spatula-project.github.io
- https://www.nature.com/articles/d41586-025-00751-7
- https://octym.proofig.com/
- https://tech.eu/2026/09/08/sci2sci-raises-eur12m-to-build-trusted-ai-infrastructure-for-regulated-industries/
- https://theaiworld.org/news/danish-startup-flare-raises-36m-for-ai-knowledge-validation
- https://manusights.com/blog/ai-manuscript-review-tools-compared
- https://www.reproduc-io.com/
- https://runtimewire.com/article/lanyon-ai-10-6m-formally-verified-scientific-computing
- https://www.researchinformation.info/news/elsevier-acquires-clear-skies-to-strengthen-research-integrity-screening/
- https://www.elsevier.com/about/press-releases/elsevier-enhances-research-integrity-capabilities-with-clear-skies-acquisition
- https://www.morningstar.com/news/business-wire/20261203980692/pangram-raises-50-million-series-a-led-by-andreessen-horowitz
- https://www.siliconrepublic.com/start-ups/ai-detection-start-up-pangram-raises-50m-in-round-led-by-a16z
- https://techcrunch.com/2026/12/06/pangram-ceo-says-we-should-not-pretend-its-ai-detector-is-infallible/

**Tools and standards**
- https://lakefs.io/blog/lakefs-acquires-dvc/
- https://arxiv.org/abs/2505.06558
- https://arxiv.org/abs/2504.08684
- https://arxiv.org/abs/2312.07852
- https://openai.com/index/openai-to-acquire-neptune/
- https://docs.neptune.ai/transition_hub
- https://www.jisc.ac.uk/rd/projects/octopus-creating-a-new-primary-research-record-for-science
- https://proceedings.scipy.org/articles/NKVC9349
- https://quarto.org/docs/manuscripts/authoring/vscode.html
- https://communities.springernature.com/posts/statistical-errors-in-primary-studies-a-way-to-improve-meta-analytic-evidence
- https://www.silverchair.com/news/clear-skies-and-silverchair-partner-to-integrate-papermill-detection-and-journal-integrity-metrics-into-peer-review-workflows/
- https://physicsworld.com/a/how-scientific-publishers-are-fighting-back-against-fraudulent-papermills/
- https://researchsolutions.investorroom.com/2023-11-27-Research-Solutions-Announces-Acquisition-of-scite
- https://arxiv.org/abs/2605.08583
- https://arxiv.org/abs/2607.22693
- https://arxiv.org/abs/2409.11363
- https://arxiv.org/abs/2504.01848
- https://arxiv.org/abs/2507.18901
- https://www.i4replication.org/blog/the-ai-replication-engine-first-experiments-and-whats-next
- https://www.ncbi.nlm.nih.gov/pmc/articles/PMC8311796/
- https://community.data.4tu.nl/2025/07/09/codecheck-in-practice-how-tu-delft-and-4tu-researchdata-are-making-reproducibility-happen/amp/
- https://www.wikidata.org/wiki/Q141269763
- https://blog.trailofbits.com/2024/11/14/attestations-a-new-generation-of-signatures-on-pypi/
- https://github.com/in-toto/attestation
- https://openai.com/index/agentic-ai-foundation/
- https://agents.md/
- https://modelcontextprotocol.io/specification/2025-11-25/changelog
- https://github.com/k-dense-ai/scientific-agent-skills

**Market and comparables**
- https://techcrunch.com/2025/11/17/sakana-ai-raises-135m-series-b-at-a-2-65b-valuation-to-continue-building-ai-models-for-japan
- https://siliconangle.com/2025/12/18/edison-scientific-raises-70m-build-autonomous-ai-scientists-research
- https://menlovc.com/perspective/ai-will-write-all-the-code-mathematics-will-prove-it-works/
- https://siliconangle.com/2025/11/25/harmonic-ai-raises-120m-1-45b-valuation-advance-mathematical-reasoning/
- https://techcrunch.com/2025/09/30/former-openai-and-deepmind-researchers-raise-whopping-300m-seed-to-automate-science/
- https://finance.yahoo.com/news/exclusive-ai-lab-lila-sciences-101645837.html
- https://www.globenewswire.com/news-release/2026/03/18/3258464/0/en/autoscience-raises-14m-to-build-the-world-s-first-automated-ai-research-lab.html
- https://www.rdworldonline.com/doe-genesis-mission-platform-funding-call/
- https://news.microsoft.com/source/2018/06/04/microsoft-to-acquire-github-for-7-5-billion/
- https://investors.coreweave.com/news/news-details/2025/CoreWeave-to-Acquire-Weights--Biases---Industry-Leading-AI-Developer-Platform-for-Building-and-Deploying-AI-Applications/default.aspx
- https://sacra.com/research/benchling-github-of-biotech
- https://codeocean.com/press-release/code-ocean-announces-21-million-in-funding-to-accelerate-in-biotech
- https://in.marketscreener.com/quote/stock/RESEARCH-SOLUTIONS-INC-15295099/news/Research-Solutions-Inc-completed-the-acquisition-of-Scite-Inc-for-20-9-million-45517866/
- https://researchsolutions.investorroom.com/2026-11-23-Research-Solutions-to-Join-KnowledgeWorks-Global-Ltd-,-a-CJK-Group-Company-in-All-Cash-Acquisition
- https://projects.propublica.org/nonprofits/organizations/461496217
- https://www.renaissancephilanthropy.org/insights/lean-fro-and-mathlib-receive-10m-from-xtx-markets-founder-alex-gerko-to-further-advance-the-use-of-ai-for-mathematical-research
- https://www.casd.eu/en/le-centre-dacces-securise-aux-donnees-casd/certification-de-resultats-cascad-casd
- https://retractionwatch.com/2023/12/06/wiley-to-stop-using-hindawi-name-amid-18-million-revenue-decline
