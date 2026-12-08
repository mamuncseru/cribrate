# cribrate v2: design

*Status: proposal, revision 3. Nothing in this page is built unless it says
so. Revision 1 synthesised five position memos (a researcher running many
parallel AI threads, the platform lead of an AI-scientist pipeline lab, a
meta-science and reproducibility group, a developer-tools architect, a
verification specialist) and an earlier outside assessment of v0.1.1.
Revision 2 addresses three independent expert reviews of revision 1 (a
researcher who would use it daily, a lab and integration engineer, a
meta-science sceptic); what each asked for and what changed is logged in
the appendix. Revision 3 incorporates the survey of related work, tools,
competitors and market in [landscape.md](landscape.md) (2026-12-08): a new
section 1a on related work and positioning, changes to `trace`, `lean`,
`citation`, the brief, interoperability, the evaluation plan and the
roadmap, and a tracked threat list; the appendix lists them. Where sources
disagree, the decision and its reason are given
in place, marked **Decision**. Where this page and
[design-v1](design-v1.md) differ, this page holds for v0.2 onwards;
design-v1 remains the record of why the current core looks the way it
does.*

---

## 1. Problem and thesis

**The bottleneck.** AI assistants now produce research output (experiment
runs, analyses, draft papers, Lean proofs, literature summaries) faster than
the person responsible for it can review it. One researcher with seven
assistant threads receives several reports a day, each with dozens of
numbers; a lab running autonomous pipelines receives hundreds of candidate
findings a week. Before anything is published or acted on, a human expert
still has to take responsibility for it. We expect that requirement to hold
for at least the next decade, for legal, institutional and epistemic
reasons. The expert's attention is the scarce resource, and today much of
it is spent finding dull errors: a number in the report that does not match
the log, a figure from a stale run, a gain inside seed noise, an evaluation
script that quietly changed between baseline and treatment, a citation that
does not say what the draft says, three runs reported out of seven.

**The thesis.** Most of those dull errors can be found by machine, if the
machine can connect each statement to the artifact that should support it,
and most of the fixing can be done by the assistant that made the error,
without the expert. So cribrate v2 does four things, in this order:

1. **Cold start**: with no setup at all, `cribrate scan report.md
   --against runs/` says, for each result-like number in an agent's report,
   whether a matching value exists in the run artifacts, whether only a
   nearby or stale value exists, or whether nothing matches. Nothing is
   written to the repository.
2. **Capture**: claims are recorded by the assistants and pipelines that
   make them, through a protocol they can call (MCP, a CLI with JSON, or a
   fenced block in a markdown report), not written by hand in YAML.
3. **Sift and return**: deterministic checks decide what can be decided.
   Each number is graded by how deep its provenance goes (section 6.2):
   *matches a file*, *from a run the tool observed*, *recomputed by the
   tool*, or *untraced*. Everything an assistant can fix (a failure, an
   untraced number, a missing exclusion reason) goes back to the
   assistant as a task, not to the human.
4. **Hand over**: what remains, across all of the expert's projects, is
   grouped by project and report into one queue. For internal work the
   expert's usual decision is one keystroke: *accept* (build on this) or
   *kill* (stop this thread). For publication, a one-page brief says which
   choices the assistant made, what nothing established, and how deep the
   provenance of each number goes, and the expert signs it.

A correction to the owner's framing, which every memo and review made in
some form: deterministic checks almost always establish **provenance and
consistency** (this number came from that file, the file came from that
run at that commit, the code still produces it), not **validity** (this is
the right metric, there is no leakage, the baseline was tuned fairly). A
number that matches a file only shows that the prose agrees with an
artifact the same agent may have written. cribrate's job is to take the
provenance work off the expert entirely, to say plainly on the page they
sign which validity questions nobody checked, and to let AI help with
validity in the only way that does not lower the signature's meaning: by
producing checkable attacks (section 7.9), never verdicts.

**Outside evidence for the thesis.** Two 2026 studies measure exactly the
errors `trace` targets, and both favour deterministic checks over model
verifiers. In a study of nine research agents (arXiv 2610.38691, 256
hand-labelled numerical claims), about four in five unsupported numbers
were not invented: they were real values taken from the wrong run, metric
or experiment. A deterministic checker certified claims at over 90%
precision (78 of 85, kappa 0.89), while an LLM verifier accepted about
three times as many of the misattributed numbers. In the Study Contracts
work (arXiv 2610.11754), a rule-based checker caught all 8 registered
mutations, while LLM judges flagged 104 of 144 mutated cases; its authors
warn that this is not a head-to-head comparison. Neither study measures
cribrate, and neither replaces the pilot (section 10). They do change one
design rule: matching a value is not enough, because the misattributed
number *does* match a file. The binding must also name the run it comes
from, and a value that also appears elsewhere is ambiguous (section 7.2).
The other evidence (failure audits of AI-scientist systems, hallucinated
citations at NeurIPS 2025, venue policies that name a responsible human
without giving them a method) is collected in landscape.md, section 2.

**Positioning.** **Decision**: the documentation describes cribrate as
*CI and review for research claims*. The long-term ambition is a shared
layer for research claims comparable to what hosted git did for code
(section 4.1), but that layer is built only after outside producers and
readers exist. The sceptic review's point is accepted: git won because it
solved its author's own problem locally with no network dependency, and
that is the bar for v0.2.

**What success means.** Less verifying time for the responsible expert, at
no loss in errors caught, with a signature whose meaning is stated exactly
and measured rather than asserted. Measured as in section 10:

- **Headline**: recall of planted errors, per error class, with and
  without the tool, including validity errors the tool cannot detect
  (section 10.2).
- **Primary saving**: expert minutes per report and per signed claim.
- **Guard metrics** (any one getting worse means the saving is not real):
  errors found after acceptance or signing; question precision (fraction
  of questions the expert answers "matters"); scan precision (fraction of
  flagged numbers that were real results).

None of these has been measured. No figure for time saved will appear in
the README until it has been. The README's first example will be a real
error from the owner's projects that `scan` or `trace` caught and a quick
read missed; until one is documented, the README says so and shows the
cold-start scan on a public example.

**What would show the thesis is wrong.** Most real errors in the owner's
projects are validity errors no check reaches, and the tool's green
provenance makes them *more* likely to be accepted (planted validity
errors caught less often with the tool than without); or the cost of
capture and binding exceeds the reading it saves; or question precision
stays below about one in three, which trains the expert to press
"harmless" by reflex.

---

## 1a. Related work and positioning

Each part of cribrate exists somewhere already: proof kernels and proof
checkers, re-run and provenance tools, citation checkers, recomputation of
printed statistics, signed experiment records, and chain-of-evidence audits
inside a single research system. Seven pieces of 2026 work are close
enough that an outside reader will ask how cribrate differs. Details and
sources are in landscape.md, sections 3 and 5; where only an abstract was
read, that is said.

| Work | What it does | Where it is ahead of cribrate | What cribrate does that it does not |
|---|---|---|---|
| "Trust, but verify, audit and attribute" (Eigner, Süli, Hollós; arXiv 2611.13042, Nov 2026; abstract only) | A domain-independent, human-in-the-loop framework: validated tools with different grounds for trust (Lean, Wolfram, MATLAB, Python/R), a fidelity audit, human decision points, and a report attributing work to the human and the AI. Two implementations (mathematics, statistics), with run records on Zenodo. | It exists in two domains, with published run records; it covers computer algebra, which cribrate has no check for; its attribution report is what venues are starting to ask for. | The abstract mentions no testing of the checks themselves, no commit-order check and no signatures. **The closest conceptual prior art**; the comparison will be revised when the full text is read. |
| Study Contracts (Waks, Glocker; arXiv 2610.11754, Oct 2026) | Pre-declared choices, run obligations and claim scope, bound to execution evidence and checked by deterministic rules. | Its protocol model (what the study promised to run and report) is more complete than `git-order` plus `rule`; it has a published mutation evaluation. | A residual queue for a named person and a signed brief; checks for numbers in prose (`scan`, `trace`); checks of checks beyond its registered mutations. |
| K-Veritas (Keita, Homan; arXiv 2605.08586, 2026) | Signed, sealed records of how ML results were produced, in a public registry, with a Go reference implementation the authors call unfinished. | A public registry; cribrate's external anchoring is not built (9.5). | Per-requirement checks and questions for a person, not only a sealed record; any field, not only ML. Treated as a partner on a shared format (6.7). |
| Google Science One / CoE Audit (arXiv 2605.26340; blog, Jul 2026; prototype) | Builds chains of evidence while it writes; a Claim Verifier and an audit of scores, specification violations, references and method-code alignment. | Evidence is recorded at generation time, so it has no capture problem; it attempts method-code alignment, which cribrate leaves to a person or the adversary (7.9). | Neutral across producers; no LLM verdicts (its method-code alignment is partly an LLM judge); a human sign-off with a stated meaning, which it does not describe. |
| sciwrite-lint (arXiv 2604.08501, Apr 2026; open source) | A local linter for papers: reference existence, metadata, retraction, claim support, numbers in text against tables; per-reference reliability scores and an experimental "SciLint Score". | Works on a paper today with no artifacts or setup; already checks retractions (cribrate adds this, 7.1). | Numbers checked against the run artifacts rather than against the paper's own tables; support of a source left to a person rather than to a model; no score. |
| ReAgent, "Beyond the Text: Verifying That Agent-Written Papers Are Backed by Their Artifacts" (Shen et al.; arXiv 2609.22111, Aug 2026) | LLM agents (GPT-5.4) extract claims from an agent-written paper, audit the repository statically (is the claimed method, configuration and data really implemented: hardcoded results, shell implementations, fabricated hyperparameters, leakage) and dynamically (re-run the experiments and compare the metric). 96 repositories from AutoSOTA; 70.8% overall audit accuracy against a manual audit, versus 35.4% for Codex. | It re-runs whole repositories automatically and attacks method-code consistency, a validity question cribrate does not decide. Its finding that 8 of 33 repositories reproduced their numbers despite static inconsistencies is direct evidence for 6.2: *recomputed* does not mean *valid*. | Every verdict in it comes from a model, so it is the kind of verifier 2610.38691 found lenient; its claims are extracted by a model rather than bound by a closed selector to a named run; it does not describe checking every number in the text. cribrate also tests its checks, queues residuals for a named person and signs. |
| "From Fluent to Verifiable: Claim-Level Auditability for Deep Research Agents" (Rasheed et al.; arXiv 2602.13855, Feb 2026) | A perspective paper with no system. Proposes an "Auditable Autonomous Research" standard with four metrics (provenance coverage, provenance soundness, contradiction transparency, audit effort) and persistent claim-evidence provenance graphs. | Contradiction transparency: cribrate reports stale and ambiguous sources, but has no model of evidence that conflicts across sources. | An implementation. Its "audit effort" is cribrate's primary saving (expert minutes per report), and provenance grades (6.2) are a concrete form of coverage and soundness; the pilot can report in those terms. |

**ReAgent and `trace`/`scan`.** The overlap is in goal, not mechanism.
Both ask whether a paper's numbers are backed by artifacts. ReAgent answers
with model agents at the level of a claim and a repository, and its
dynamic audit corresponds most closely to cribrate's `rerun` and the
*recomputed* grade; its static audit corresponds to `parity`, the
adversary and a person's reading. `scan` and `trace` work at the level of
each number, deterministically, against a named run, and are cheap enough
to run on every report. The two are complementary: a ReAgent-style static
finding is exactly the kind of checkable attack 7.9 admits, and its
taxonomy extends the planting catalogue (10.2).

**What no surveyed work does, stated precisely** (landscape.md, section 6):

1. **Checks of checks**: mutation of research tests with equivalence
   filters, rescaling of a pre-registered rule to show it can change its
   verdict, and differential comparison required to cover inputs with
   differing answers. Only Lean proof checkers do anything comparable, and
   only for proofs.
2. **A residual-question queue** for the named responsible person, across
   projects, each question tied to the exact lines at issue. Publisher tools
   flag issues to editors; CODECHECK gives a third party's certificate.
3. **Signatures bound to content**, on a brief that says what machines
   established, what the signer decided and what nothing established;
   verifiable offline, and lapsing when the content changes.
4. **No model verdicts and no score.** Model output is admitted only as
   something a tool can check. Competitors either score (sciwrite-lint) or
   let a model decide (ReAgent, parts of CoE Audit, AI Scientist's
   reviewer).
5. **Delivery to any assistant** (CLI, MCP, AGENTS.md, Agent Skills), so
   verification is not tied to the platform that generated the work.
   sciwrite-lint is also a local tool any assistant could run; the
   difference is that cribrate is a protocol the assistant records claims
   into and receives tasks from, while the platform audits (Science One,
   AI Scientist) check only their own system's output.

**Where cribrate is behind all of them.** Most of them have published
results; cribrate v0.1.1 has one user, and nothing in this design has been
measured. 2611.13042 and ReAgent cover ground cribrate deliberately leaves
to a person (computer algebra, method-code alignment). Science One avoids
the capture cost cribrate must pay. The difference that matters is
therefore a claim to be tested, not an asset: that deterministic checks,
tested themselves, plus a small residual for a person, cost the expert less
than reading, and catch more than a model verifier. Section 10 now
includes an LLM-verifier arm for that reason (10.3).

**Decision**: the README and any paper cite these works and state the
differences above. No claim of novelty is made for any single part.

---

## 2. Users and their jobs

### 2.1 The individual researcher running parallel AI-assisted projects

This is the first user, and the owner is the first instance of it. v0.2 is
built for this seat alone.

**Job**: each morning, know which of the night's reports across five to ten
projects contain numbers that do not hold up, get those back to the agents
without retyping anything, decide in one keystroke per report whether each
thread is good enough to build on, and spend the remaining minutes on
judgment, not on cross-checking numbers.

**The first 60 seconds (no install, no setup, Windows, macOS or Linux)**

```console
$ uvx cribrate scan reports/2026-12-07-mixup.md --against runs/
reports/2026-12-07-mixup.md: 23 numbers, 11 look like results (others: years, n, hyperparameters; --all to see)

  MATCH      94.2%   runs/mixup-s1..s3/metrics.json  /test/acc  (mean of 3, x100)
  MATCH      0.6     derived: mean(mixup) - mean(cutmix) = 0.62
  STALE      93.1%   matches runs/cutmix-s2-old/metrics.json; newer sibling runs/cutmix-s2/ has 92.4
  NEAR       1.83    nearest: 1.79 in runs/mixup-s3/metrics.json /test/loss
  NO SOURCE  d=0.41  no artifact value rounds to 0.41
  ... 6 more MATCH
Nothing written. --save to keep this as a report record; --json for the agent.
```

These are leads, not verdicts: a MATCH found by searching is a *candidate*
(the value exists somewhere), and ambiguous matches are reported as such
(section 7.3). Even so, this is the morning's worst failure caught with no
setup: a number the agent never produced, or took from a stale run.

**Daily loop once a project is registered**

1. Assistants work in each project. At the end of a report they call
   `scan_report` and `ingest_report` (MCP) or the CLI equivalents, as the
   installed instructions tell them. The untraced list goes to the
   assistant first: it binds each result number to its source, or marks it
   "not a result" (which is counted and sampled, section 8.4).
2. Checks that need no execution (`trace`, `freshness`, `parity`, run
   accounting) run at ingest. Executing checks run only when approved by
   the human (section 7.7).
3. Failures become tasks. A new assistant session in a registered project
   is told to call `list_tasks` first; if no session picks a task up,
   `cribrate tasks --prompt PROJECT` prints a self-contained prompt to
   paste into any assistant (section 5.5).
4. Morning: `cribrate inbox`. One table across projects, grouped by project
   and then by report:

   ```
   mixup-ablate / report 2026-12-07   9 claims  7 traced  1 FAIL (agent, 2h)  1 NEEDS YOU (est. 2 min)
   paper-draft  / sec4 rewrite        5 claims  5 traced  0 FAIL              0 NEEDS YOU        [a]ccept
   ```

5. `a` accepts a report for internal use (build on it), `k` kills the
   thread, `enter` opens the one question. A clean report is accepted with
   no brief.
6. For publication: `cribrate brief CLAIM`, tick each "not established"
   item, `cribrate sign CLAIM`.

The value must arrive on day one, before anyone else reads a brief. The
outside assessment was right that, for a single researcher, nobody yet
demands signed output. In this seat the signature is a by-product; cold
start scan, the returned tasks and accept/kill are the product.

### 2.2 Labs and companies running autonomous "AI scientist" pipelines

**Job**: stop most of the 300 to 500 weekly candidate findings from ever
reaching a PI, return them to the pipeline with machine-readable reasons,
and give each PI a bounded, deduplicated queue for the survivors. Show the
lab director whether signatures still mean attention at volume.

**Daily loop**

1. Overnight, the orchestrator submits each finding (`cribrate submit
   finding.json --project <id>`, or the MCP tool with an explicit project)
   with references to runs already logged in MLflow, W&B, DVC or a Slurm
   job, and the artifact digests recorded at the end of each run.
2. Checks run from existing evidence. Nothing that cost GPU-days is
   re-executed by default; the verifier, not the author, samples a fraction
   for spot reruns under a budget. Agent-written commands run only under
   the lab's execution policy (section 7.7).
3. A gate returns findings that fail deterministic requirements (for
   example fewer than five seeds, an excluded run that flips the
   conclusion, or an evaluation harness that differs between baseline and
   treatment).
4. Each PI runs `cribrate queue --signer me --budget 45m`. Identical
   questions (the same harness line in thirty findings) are asked once,
   with the context of each affected finding shown before publish-scope
   signing (section 8.4). Canaries are on by lab policy.
5. PIs accept for internal use (feeds the next pipeline round) or sign for
   publication with an authenticated key; policy can require a second
   signer and a statement reading.
6. A weekly report: PI-minutes per signed finding, canary catch rate per
   signer with confidence intervals, audit agreement.

This seat needs a configurable, lock-free store and multi-machine sync
(v0.2b, section 4.3), then a shared store and organisational identity
(later). It may be the larger market; it is not the first build, because
the owner's own use is the only feedback loop we have.

### 2.3 Meta-science and reproducibility groups

**Job**: given a submission from an AI-assisted author or lab, check
offline, without installing the author's environment or trusting their
repository, what was established and how deep each number's provenance
goes; see a lower bound on attempts made versus reported; draw their own
audit sample; and publish error rates across many submissions.

**Loop**: receive an exported package (section 6.7); `cribrate verify
--crate paper.crate.zip --signers <their list>` recomputes digests and
signatures without executing anything; read the predicate; draw an audit
with a committed random draw; rerun one sampled claim in their container;
record a signed audit under their own identity.

**Decision**: this seat is served when a named outside group asks for it.
Until then only the parts that the first two seats also need are built:
the spec, test vectors and a small verifier in a second language (v0.2b).
Exports to in-toto and RO-Crate wait for a requester (section 11).

---

## 3. Principles

### Carried over from v1

1. **Models prepare, tools decide.** A model writes the test, the binding
   from a number to its source, the Lean witness, the quotation, the
   attack. The verdict comes from something that cannot be talked into it:
   a kernel, an exit status, a numeric comparison, a string match, a
   digest, a commit graph.
2. **Check the checks.** A check that could not have failed establishes
   nothing and is reported as such (section 7.6).
3. **Bind everything to content.** Results, answers and signatures are
   immutable, content-addressed records; state is computed from records
   and current content, never stored; a change makes what was about the
   old content stop applying, and says which.
4. **No score, no badge.** For each requirement, the brief says how it was
   established and how deep the provenance goes. The best a claim's
   machine status can be is CONSISTENT, never "verified" or "pass".
5. **The person's part is explicit, small and never zero.** A formal
   statement is always read by a person. A written proof with no
   formalisation is read in full.
6. **Say what is not protected.** The threat table (section 9.3) and its
   "what remains" column are part of the design, not a footnote.
7. **Measure the method.** Until audits and planted-error studies exist,
   the report says its own reliability is unmeasured.

### New in v2

8. **The format and protocol are the product; the CLI is one client.**
   The object format, canonical encoding and digest rules are specified
   tightly enough that a second implementation reaches the same ids and
   verdicts (section 4.5).
9. **Value before setup.** The first useful output needs no install, no
   configuration and no file in the repository. Every later step must pay
   for itself before the next is asked for.
10. **Capture is free or it does not happen.** No human writes a claim file
    in the normal path. Assistants and pipelines emit claims; humans see
    them as changes to a report.
11. **Agent-fixable work goes to the agent.** Failures, untraced numbers,
    missing reasons and imprecise bindings are tasks for the assistant.
    The human sees what the assistant tried and could not fix, plus counts.
12. **Do not trust what the author wrote about its own work; compute what
    it implies.** Exclusion reasons, bindings and importance are inputs the
    reviewed agent controls. The tool computes their effect (does an
    exclusion change the conclusion, did the artifact come from an
    observed run) and never lets them rank the human's queue.
13. **Check what the assistant chose, not only what it produced.**
    Tolerances, narrowed inputs, runs cited out of runs observed,
    exclusions, numbers marked "not a result", questions resolved after the
    agent read them, checks edited after results: these are listed first
    on the brief.
14. **The human queue has a noise budget.** Every mechanism that can put a
    question in front of the expert is judged by its precision. A class
    that is mostly noise is demoted to a count, with a random sample still
    shown.
15. **Never re-run what is expensive by default.** Verify from existing
    evidence; rerun the cheap stage; sample expensive reruns, with the
    sampler chosen by the verifier and recorded.
16. **Count the denominator, as a lower bound.** Attempts are logged and
    observed; a brief says "at least n attempts observed" and how far that
    count can be trusted, in the same line.
17. **Nothing the agent wrote executes without a human's approval.**
    Agent-written commands run through the MCP server only after a human
    approved that exact check specification (section 7.7).
18. **Human records are authenticated or labelled as forgeable.** Human
    steps are absent from the agent surface by construction, but a file
    write can forge anything unsigned; the brief says which records a
    process with write access could have produced (section 9.2).
19. **Same bytes, same digest, on every platform and in every
    implementation.** The rule is in the spec and depends on nothing in
    the environment (no git configuration, no locale).
20. **Plain words.** Report, thread, claim, check, question, task, brief;
    accept, kill, sign, allow; FAIL, NEEDS YOU, CONSISTENT, SIGNED.
    Internal terms stay internal.

---

## 4. Architecture

### 4.1 Two layers

**The local layer (open, ships first)**

- **Spec**: JSON Schemas (draft 2020-12) for report, claim, evidence,
  attempt, result, answer, decision, signature, audit, question, task and
  the CLI output envelope; the canonical encoding and digest rules (4.5);
  the trace selector and reducer language (7.2); conformance vectors in
  `spec/vectors/`. A third party must be able to write a verifier from the
  spec alone, and a second-language verifier in CI proves it (v0.2b).
- **Core**: a Python library with a stable public API (`cribrate.api`).
- **Clients of the core**: the CLI; the MCP server; check plugins (7.10).
- **Store**: content-addressed and lock-free (4.3), in a per-user location
  by default, outside the repository.
- **Per-user registry**: projects, their origins and the user's identity.

**The shared layer (later, conditional)**

A git remote holding store contents (v0.2b, for the owner's own machines),
later possibly a small append-only HTTP store speaking the same format;
team review queues; public verification pages rendered from an export with
verification done by the reader; CI integrations that post a brief on a
pull request. None of this is designed in detail here, on purpose: a hub
built before outside producers exist would freeze formats around one
person's habits. Each item starts only when a named outside group asks for
it (section 11).

### 4.2 Language, runtime, distribution

**Decision: stay in Python (3.10+) for the core, CLI and MCP server.**
Research code is mostly Python, so reading pandas/numpy outputs, notebooks,
MLflow and W&B exports is easiest there; the existing code and tests carry
over; `cryptography` ships wheels everywhere; `uv` makes installation one
command on every platform.

**Decision (changed in revision 2): the MCP server is built on the official
low-level `mcp` Python SDK, as an optional extra `cribrate[mcp]`**, not on
a hand-written JSON-RPC server and not on the higher-level framework. All
three reviews asked for this. Protocol drift in a young specification then
costs a version bump, not a rewrite; protocol version negotiation,
structured output and tool annotations come from the SDK. The tool surface
is defined in our spec and does not depend on the SDK.

Core dependencies stay small: `pyyaml`, `cryptography`, `platformdirs`.
Optional extras: `mcp`, `parquet` (`pyarrow`), `notebook` (`nbformat`,
`nbclient`). Windows process handling uses `ctypes` directly (4.6), so
`psutil` is not needed.

Distribution: PyPI wheels; `uvx cribrate` for the zero-install path; `uv
tool install cribrate` or `pipx install cribrate` for daily use.
Generated assistant configurations always pin the version (`uvx
cribrate[mcp]==X.Y.Z mcp`, or on Windows the absolute path of the
installed `cribrate.exe`), never an unpinned `uvx cribrate`, which would
fetch whatever is on PyPI at every assistant start and could run a server
newer than the CLI. `cribrate agents check` flags a mismatch. Conda-forge
later.

### 4.3 Storage

**Decision (changed in revision 2): everything lives in the store outside
the repository by default.** Registering a project writes nothing into it.
The researcher review was right that collaborators will not accept seven
tool files and a records directory in a shared repository, and the lab
review was right that pipelines need a store they can place.

- **Location**: `CRIBRATE_STORE`, else `store:` in the user config, else
  the platform data directory (`%LOCALAPPDATA%\cribrate\store` on Windows,
  `~/.local/share/cribrate/store` on Linux, `~/Library/Application
  Support/cribrate/store` on macOS). On HPC, put it on node-local or
  project scratch disk and sync (below); in containers and CI, mount it.
- **Layout**: one file per record or attempt, named by its id, sharded by
  id prefix, written by write-to-temporary then atomic replace. Nothing is
  ever modified in place, so there are no locks: two writers of the same
  record write the same bytes. This is safe on NFS and Lustre, where
  `O_EXCL` locks and pid-based stale detection are not, and it removes
  pid reuse on Windows from the picture.
- **Attempt ledger digest**: a Merkle root over the sorted attempt ids,
  computed when it is read or anchored, not a running chain that needs a
  serialised writer.
- **Project identity**: a random `project_id` stored in the registry with
  its origin (git remote URL, if any, and root path). When two different
  origins present the same id (a fork, a copied template), cribrate warns
  and refuses to merge them until the user says which is which.
- **In the repository, opt-in only**: `cribrate.yml` if the user wants
  shared configuration; `sign --commit` copies a signature and the records
  it covers into `cribrate/records/`; `cribrate export` writes a bundle.
  The docs show how to keep `cribrate/` out of a shared repository with
  `.git/info/exclude`.
- **Multi-machine (v0.2b)**: `cribrate sync <remote>` pushes and pulls the
  store directory to a private git remote. Merge is set union and cannot
  conflict, because file names are content ids. The inbox then sees every
  machine's records.

A side effect that matters for trust: approvals (`allow`), answers and
decisions are written outside the workspace, so a sandboxed assistant
whose writes are confined to the workspace cannot forge them. Unsandboxed
assistants can, which is why section 9.2 exists.

### 4.4 Records, schema 2 and compatibility

Records keep their v1 shape: `schema`, `kind`, `claim`, `subject`,
`actor`, `at`, `supersedes`, `body`, `sig`; the id is the sha256 of the
canonical encoding without the signature; merge is set union; disagreement
is `conflict`. Readers upcast schema 1.

New kinds: `report` (a version of an ingested or scanned report), `claim`,
`evidence`, `attempt`, `run` (an observed run: argv, commit, start, end,
digests of what it wrote), `task`, `decision` (accept or kill), `approval`
(allow), `canary-outcome`, `attack` (section 7.9).

Fields:

- Human records carry `shown`: the digest of the canonical, pre-render
  text of the question or brief (never terminal output, which differs in
  width, colour and code page across platforms). They also carry
  `session`: environment markers seen (agent variables such as
  `CLAUDECODE`, PTY status, parent process name). These are recorded,
  never used to refuse, and printed only as "unauthenticated
  circumstances" (section 9.2). Time on screen is logged locally for
  aggregate statistics only; it is not a record field and not on the
  brief.
- Result and claim records carry `prepared_by`: agent, model id, model
  family, version, session or trace digest, when known. "Unknown" is a
  value, not an omission.
- Large values (shown text, diffs, scan output) go into bulk detail files
  referenced by digest, so records stay small and diffable.

**Claim identity.** Identity is assigned at capture: a ULID, with a
human-readable slug as a display alias. Two parallel sessions that both
choose `mixup-beats-cutmix` get two claims, shown with a short id suffix.
Every edit is a new claim record that supersedes the previous one. The
record set is authoritative; claim files and fenced blocks are inputs that
ingest turns into records.

**Compatibility policy.**

- **One protocol version** (for example `2.0`, `2.1`) governs the CLI
  envelope, the record schema and the MCP tool set together, with semver.
  The package version is separate; `cribrate version --json` and the MCP
  `serverInfo` list the protocol range a build supports.
- Records carry the protocol major as `schema`. Within a major, the top
  level never changes; extensions go only into `body.ext`, which the id
  covers.
- A reader that meets a schema major it does not know reports the record
  as **TOO-NEW**, never as corrupt, and refuses to sign over it. Only a
  record that fails validation under a schema the reader knows is corrupt.
- Schema 2 is frozen at the end of v0.2b, after `scan` and `trace` have
  been in daily use and the second-language verifier passes the vectors.

### 4.5 Canonical encoding and digests

All three reviews converged here, and the lab review showed that revision 1
was not deterministic. **Decision**:

- **Canonical JSON is RFC 8785 (JCS)**: UTF-8, keys sorted by UTF-16 code
  unit, numbers in the ECMAScript shortest form, no insignificant
  whitespace. All strings are NFC-normalised before encoding. NaN and
  Infinity are rejected.
- **Measured values are decimal strings** (`"0.9132"`), never JSON floats,
  in every hashed record. JSON numbers are used only for integers and
  configuration. This keeps trace comparisons exact (7.2) and makes float
  formatting irrelevant to ids.
- **Files on disk**: every record is read and written with explicit
  `encoding="utf-8"` and `newline="\n"`. Nothing depends on the locale
  (revision 1's `write_text()` would have used cp1252 on Windows and
  corrupted non-Latin names).
- **Artifact digest rule**, stated fully in the spec and depending on
  nothing outside the file's path and bytes:
  - a file is **text** when its extension is in the spec's text list
    (source and prose: `.py .r .jl .lean .md .tex .bib .txt .yml .yaml
    .toml .cfg .ini .sh .ps1 .ipynb .json`) **and** the whole file is
    valid UTF-8 with no NUL byte; a leading BOM is removed;
  - text files are hashed after CRLF→LF; every other file, including
    CSV, TSV and other data, is hashed as raw bytes;
  - per-path overrides in `cribrate.yml` (`digest: {"data/*.csv":
    text}`), which is itself part of the subject;
  - the digest records which rule applied (`sha256-text` or `sha256-raw`).

  git and `.gitattributes` are never consulted, so a git checkout, a zip
  export and a plain copy hash alike. Because git with `autocrlf` rewrites
  CSV files on Windows checkouts, `cribrate doctor` warns when a raw-hashed
  file is tracked by git without `-text` in `.gitattributes`. Consequence,
  stated in the docs: a line-ending-only change to a source or prose file
  does not lapse anything; the same change to a data file does.
- **Vectors** in `spec/vectors/` from v0.2a: non-ASCII names, floats
  rejected, decimal strings, CRLF, BOM, invalid UTF-8 after the first 8 KiB,
  NFC/NFD pairs, case-colliding paths. A roughly 150-line canonicalise-and-id
  verifier in a second language (JavaScript, run with Node in CI) must pass
  them before schema 2 is frozen.

### 4.6 Cross-platform plan

Windows is a soundness issue first. CI runs the full suite on
`ubuntu-latest`, `windows-latest` and `macos-latest` from v0.2a, plus a
cross-checkout digest test (the same commit with `autocrlf=true` on Windows
and `false` on Linux must give identical subjects).

| Problem in 0.1.1 | v2 |
|---|---|
| Files hashed as raw bytes | The spec'd rule in 4.5. |
| Records read and written in the locale encoding | Explicit UTF-8 and LF everywhere (4.5). |
| Paths stored as OS strings | NFC-normalised, `/`-separated, project-relative. `lint` rejects Windows reserved names (`con`, `nul`, `aux`, `com1`…) and paths that collide case-insensitively. |
| Globs depend on the file system | Glob matching is case-sensitive, results are sorted by NFC code point, and a glob that matches two paths differing only in case is refused. |
| Every command run through `bash -c` | `run:` is an argv list. A string is allowed only with an explicit `shell: bash \| sh \| pwsh \| cmd`. argv[0] is resolved with `shutil.which`, so `PATHEXT` applies on Windows. |
| `setup:` shell lines | `launcher:` (an argv prefix such as `["uv","run"]`, `["pixi","run"]`, `["conda","run","-n","x"]`, `["Rscript"]`) and `env:` (lockfile or image digest). `.bat`/`.cmd` launchers need `cmd.exe` and careful quoting (the BatBadBut class of bugs), so cribrate prefers `conda.exe` or the environment's own `python.exe`, and quotes per `cmd` rules when it must use a batch file. `conda run` and `pixi run` argv are tested on `windows-latest`, including paths with spaces. |
| `os.killpg` for timeouts | One `proc.py`: process groups on POSIX; on Windows a Job Object created through `ctypes` with `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` and `CREATE_NEW_PROCESS_GROUP`, so the whole tree dies on timeout or when cribrate exits. |
| Environment scrubbing | The kept set on Windows always includes `SYSTEMROOT`, `COMSPEC`, `PATHEXT`, `TEMP`, `TMP`, `USERPROFILE`, `LOCALAPPDATA`, `APPDATA`, without which child Python and many tools fail. |
| `fcntl.flock` | No locks at all; the store is lock-free (4.3). |
| Atomic writes via rename | `os.replace` with a short retry on Windows, where a virus scanner or indexer may hold the file. |
| Long paths | `\\?\` prefixes on Windows wherever cribrate builds paths, including its own copy routine (not `shutil.copytree`); `core.longpaths` set for worktrees; a deeply nested scratch copy tested in CI. |
| Terminal | UTF-8 output forced; ANSI colour via virtual-terminal mode on Windows 10+ and only as redundancy; `--plain` unchanged. |
| Scratch copies | `git worktree add --detach` plus untracked-but-not-ignored files when in git, which is much faster on NTFS; plain copy otherwise. |
| Emit helper and notebooks on Windows | The emit helper is tested with paths containing spaces and non-ASCII characters. Notebook re-execution through `nbclient` sets the selector event loop policy on Windows and records the kernel spec in the `env` digest. |

Lean works on Windows through `elan`, so the `lean` check is not POSIX-only.
SSH signing with the OpenSSH shipped in Windows 10 and later, including
FIDO keys, must be tested in CI, not assumed.

---

## 5. Integration with AI assistants

### 5.1 Shape

An MCP server for assistants that speak MCP; the CLI with a stable JSON
protocol for everything else; a fenced-block convention for assistants
that can only write files; one short canonical instruction text installed
at user level. No per-assistant plugins.

### 5.2 MCP server (`cribrate mcp`, stdio)

**Project resolution.** Assistants start MCP servers from a working
directory that is often not the project (Cursor's global configuration,
Antigravity's, Codex's). So every tool takes an explicit `project` (a path
or `project_id`). When it is absent, the server uses the MCP roots the
client provides; when there are none or several, it returns an error with
code `E_PROJECT_UNRESOLVED`. It never falls back to its own working
directory.

**Long calls.** `run_checks` returns a job id at once, sends
`notifications/progress` while it runs, and is polled with
`get_status(job=...)`. No tool call blocks past a few seconds, so client
tool timeouts do not apply.

**Transport.** stdio in binary mode, UTF-8, LF framing; all logging to
stderr, and a guard that fails loudly if anything else writes to stdout.
Protocol version is negotiated by the SDK; every tool returns
`structuredContent` that mirrors the CLI JSON envelope, with a text
rendering for clients that ignore it; read-only tools carry
`readOnlyHint`, and tools that write records carry `destructiveHint:
false` with `idempotentHint` where true.

**Tools** (one-sentence descriptions; the set is kept small because some
clients cap or penalise large tool sets):

| Tool | What it does | Release |
|---|---|---|
| `scan_report` | Find result-like numbers in a report and match them to artifacts and bindings; returns the agent's to-do list. | v0.2a |
| `ingest_report` | Turn fenced `claim` blocks in a report into claim records, writing ids back. | v0.2a |
| `record_claim` | Create or supersede a claim: statement, number bindings, run references, tags. | v0.2a |
| `run_checks` | Start checks for a claim or report as a job; executes only approved specifications. | v0.2a |
| `get_status` | State of a job, a claim, a report or the project, with machine-readable reasons. | v0.2a |
| `list_questions` | Questions waiting for the human, read-only, so the agent can fix what they point at first. | v0.2a |
| `list_tasks` / `close_task` | Tasks returned to the agent; closing means "I made a change", never "resolved". | v0.2a |
| `log_attempt` | Append an attempt with code and config digests. | v0.2b |
| `attach_evidence` | Add an evidence record (artifact digest, external run reference). | v0.2b |
| `get_brief` | The brief as markdown. | v0.2b |
| `submit_attack` | Submit an adversary's checkable attack on a claim (7.9). | v0.2b |

**There is no `answer`, `sign`, `accept`, `kill`, `allow`, `audit` or
`waive` tool.** The human steps are not on the agent's surface at all.
This is the cheapest control available; section 9 says what it does not
stop.

**Execution policy.** `cribrate mcp --exec none|approved|all`, default
`approved`: the server runs non-executing checks (trace, scan, freshness,
parity, digests, citations) always, and executing checks (command, rerun,
rule, replicate, plugins) only when a human approved that exact check
specification (7.7). `all` exists for CI runners whose check specifications
come from reviewed repositories.

**Testing.** CI runs the official SDK client against the server on Linux
and Windows. A manual smoke matrix (Claude Code, Codex, Cursor, Gemini CLI,
Antigravity, VS Code Copilot) is run before each release; a named
maintainer follows MCP specification revisions.

### 5.3 CLI JSON protocol

- Every read command takes `--json` and returns an envelope
  `{"cribrate": "2.0", "kind": "status", "data": …}`, where `2.0` is the
  protocol version (4.4).
- Errors carry stable string codes (`E_CLAIM_SCHEMA`, `E_CHECK_ERROR`,
  `E_UNTRUSTED_REPO`, `E_PROJECT_UNRESOLVED`, `E_NOT_APPROVED`,
  `E_TOO_NEW`) besides the exit codes (0 fine, 1 a claim fails, 2 usage,
  configuration or a check that could not run, 3 questions waiting under
  `--strict`).
- `--events jsonl` streams one JSON object per line with `event` in
  `start`, `check_start`, `check_end`, `question`, `task`, `error`,
  `summary`. The final `summary` event always carries `exit` and the
  counts, because some Windows shells and wrappers mangle exit codes;
  orchestrators should read it rather than the exit code. The event schema
  is in the spec.
- `cribrate schema <kind>` prints the JSON Schema.

### 5.4 Capture: reports, threads and claims

**Reports and threads are the units the human sees.** A *report* is a
markdown or LaTeX file an agent wrote (or a pipeline's finding JSON). A
*thread* is a sequence of reports from one line of work: by default the
report's directory, or `thread:` in its front matter, or the MCP session's
declared thread. Claims live inside reports.

Paths to a claim record:

1. **Cold-start scan** (`cribrate scan <report> [--against <dirs>]`):
   numbers and citations found, matched to artifacts by search (7.3).
   Writes nothing unless `--save`, which stores a `report` record.
2. **Fenced blocks** ingested with `cribrate ingest` or `ingest_report`:

   ````markdown
   ```claim
   id: 01JEZ8K3Q4M5N6P7R8S9T0VWXY   # written back by cribrate on first ingest
   statement: ResNet-18 with mixup reaches 94.2% test accuracy (mean of 3 seeds)
   number: {text: "94.2%", from: "runs/mixup-s*/metrics.json", select: "/test/acc",
            reduce: mean, scale: 100}
   ```
   ````

   On first ingest cribrate writes the `id:` line back into the block. A
   block without an id always creates a new claim; ingest never matches
   by statement text. When a new block looks like an edit of an earlier
   one (same report path, overlapping bindings), the agent's task list
   says "possibly supersedes 01JEZ…; add `supersedes:` or leave as new".
3. **MCP `record_claim`** or **`cribrate submit finding.json`** for
   pipelines, against the same schema. YAML stays available for humans
   who want it.

**When the agent rewrites the report the next day** (the common case): the
new file is a new `report` version superseding the previous version at the
same path. Blocks with ids become superseding claim records; trace and scan
re-run against the new text; the inbox shows only the latest version, with
"changed since you last looked: 2 numbers, 1 claim". Earlier accepts and
signatures stop applying to anything that changed, and say which.

### 5.5 How a task reaches an agent

The researcher review is right that the session that wrote last night's
report has usually ended by morning. So a task must reach a fresh session
without the human retyping it:

1. **Session start.** The installed instructions say: "In a project
   registered with cribrate, call `list_tasks` before other work." Where an
   assistant supports a session-start hook (Claude Code's `SessionStart`,
   or the equivalent elsewhere), `agents install` adds one that prints the
   open task count and the first task.
2. **Paste-able prompt.** `cribrate tasks --prompt PROJECT [--thread T]`
   prints a self-contained prompt: each failure with file, value, expected
   value and the exact fix expected, plus how to report back. It works with
   any assistant, including ones with no MCP.
3. **Waiting age.** The inbox shows how long each returned task has
   waited. Tasks older than a configurable limit (default 24 hours) come
   back to the human as one line per thread ("2 tasks waiting 30h: paste
   prompt / kill thread"), never as silent rows.

### 5.6 Installing into assistants

**Decision (changed in revision 2): user-level installation is the
default; per-repository files are opt-in with `--project`.**

`cribrate agents install --for claude,codex,cursor,gemini,antigravity,copilot`
defaults to a dry run that prints a diff, writes only marker-delimited
managed blocks (`<!-- cribrate:begin -->` … `<!-- cribrate:end -->`, or
the TOML/JSON equivalent), and never overwrites an existing file's
unmanaged content. The canonical instruction text is under about 300
tokens, because it costs context in every session.

| Assistant | MCP configuration (user scope) | Instructions (user scope) | Per-project with `--project` |
|---|---|---|---|
| Claude Code | `claude mcp add --scope user` | `~/.claude/CLAUDE.md` block; optional skill; `SessionStart` and `PreToolUse` hooks in user settings | `.mcp.json`, `CLAUDE.md`, `.claude/` |
| Codex | `[mcp_servers.cribrate]` in `~/.codex/config.toml` (TOML) | `~/.codex/AGENTS.md` block | `.codex/config.toml`, `AGENTS.md` |
| Cursor | `~/.cursor/mcp.json` | printed for the user-rules setting | `.cursor/mcp.json`, `.cursor/rules/cribrate.mdc` |
| Gemini CLI | `~/.gemini/settings.json` | `~/.gemini/GEMINI.md` block | `.gemini/settings.json`, `GEMINI.md` |
| Antigravity | its user-level `mcp_config.json` | its global rules file | `AGENTS.md`, `.agents/rules/` |
| VS Code Copilot | user MCP settings | printed for user instructions | `.github/copilot-instructions.md` |

These locations change between client releases; each is verified in the
smoke matrix before a release and `agents check` reports drift and version
mismatch. On Windows, configurations name `uvx.exe` or the absolute path of
`cribrate.exe`, because some clients do not resolve shims; where a client
needs `cmd /c`, that is tested per client.

v0.2a installs for Claude Code and Codex and writes the AGENTS.md text
and a SKILL.md (Agent Skills format) carrying the same canonical text; the
rest arrive in v0.2b. MCP, AGENTS.md and Agent Skills are now all under
the Linux Foundation's Agentic AI Foundation, which lowers the risk that
one of them is abandoned; all three remain advisory, as below.

**The canonical text says**: an assistant may record claims and attempts,
bind numbers to sources, scan and ingest its own reports, write tests,
witnesses and reference implementations, run checks, read questions and
tasks and fix what they point at, and report every narrowing, tolerance
and exclusion. It must never answer, accept, kill, sign, allow, audit or
waive; edit or delete records; or change a check after a result without
saying why.

Instructions are not a control. The Claude Code `PreToolUse` hook that
denies shell calls matching `cribrate answer|sign|allow` is a **speed
bump** for a polite assistant, bypassed by `python -m cribrate`, an alias
or a script, and documented as such. The controls are in sections 5.2, 7.7
and 9.

---

## 6. The claim and evidence model

### 6.1 What a claim is

A claim is a statement someone would defend, plus the bindings that say
what supports it. Canonical form is JSON (YAML accepted):

```json
{
  "id": "01JEZ8K3Q4M5N6P7R8S9T0VWXY",
  "alias": "mixup-beats-cutmix",
  "report": "rep:3c1d…",
  "statement": "Mixup improves test accuracy over CutMix by 0.6 points (mean of 5 seeds).",
  "tags": ["vision", "ablation"],
  "numbers": [
    {"text": "0.6",
     "from": {"glob": "runs/*/metrics.json", "select": "/test/acc",
              "run": "{group}-s{seed}"},
     "group": {"pattern": "runs/{group}-s{seed}/metrics.json"},
     "compute": {"diff": [{"mean": "mixup"}, {"mean": "cutmix"}]},
     "scale": 100, "rounding": "half_up",
     "direction": "> 0",
     "excluded": [{"pattern": "runs/cutmix-s2", "reason": "crashed at epoch 40"},
                  {"pattern": "runs/explore-*", "reason": "pre-registration exploration"}]}
  ],
  "proposed": {"requires": ["analysis"], "author_importance": "high"},
  "checks": [{"id": "seeds", "type": "seeds", "min": 5}],
  "prepared_by": {"agent": "claude-code", "model": "…", "family": "…", "session": "sha256:…"}
}
```

Changes from v1:

- **Requirements are inferred from structure only.** A number bound to a
  run implies `execution`; a `compute` over groups or a `direction`
  implies `analysis`; a citation implies `sources`; a Lean theorem implies
  `derivation`, `statement`, `assumptions`; declared train and test sets
  imply `protocol`. Requirements inferred from the *wording* of a
  statement ("improves" implies a comparison) are not tool output; an
  agent may propose them under `proposed.requires`, and they are shown in
  the brief's choices section as the agent's proposal. A declared `kind`
  adds requirements; it never removes inferred ones.
- **Numbers are first-class.** Every result number in a report has a
  binding, is marked "not a result" by the agent (counted and sampled), or
  is untraced.
- **Bindings name their run** (revision 3). Every `from` carries `run:`, a
  run id or a run pattern using the binding's captures, resolved against
  the runs the tool knows (emit logs, `launch` records, imports, 6.3). A
  file that cannot be tied to the named run is refused with a task to the
  agent. Where no run record exists at all, the agent writes `run:
  unrecorded`, the number cannot rise above *matches file*, and the choices
  section says "source run not named". The reason is 2610.38691: most
  wrong numbers are real values from the wrong run, so the run, not only
  the value, is what the binding asserts.
- **Importance is advisory.** `author_importance` is shown but never used
  for ranking (8.3).

The table of needs from v1 is kept as the internal model, labelled "what
this claim requires" in the UI, with a published IRI per requirement. The
`words` command is removed.

### 6.2 Provenance depth: how deep each number goes

The sceptic review's central objection is accepted: a number that matches
a file the agent wrote shows consistency, not correctness, and a column of
PASS would work as exactly the badge principle 4 forbids. **Decision**:
every bound number gets one of these grades, shown wherever the number
appears, and the brief's labels are these grades:

| Grade | Meaning | What it rules out | What it does not |
|---|---|---|---|
| **untraced** | no binding, or the binding found nothing | — | — |
| **matches file** | the artifact's current bytes, through the selector and reducer, give the reported value | a typo, a number from nowhere, a stale copy (with `freshness`) | the file being written by hand or edited |
| **from observed run** | as above, and the artifact's digest equals the digest recorded when a run the tool observed ended (emit log, `cribrate launch`, or an imported tracker record with its digest at run end); the run record carries argv, commit and environment | a hand-written or later-edited `metrics.json` | the code computing the wrong thing |
| **recomputed** | the tool re-executed the producing stage (rerun, stage rerun, spot rerun) from raw inputs and got the value within tolerance | a file that no longer matches its code | the code being wrong, leakage, unfair baselines |

For any claim whose numbers are only *matches file*, the first item under
"what nothing established" is **"numbers not shown to come from code"**.
An artifact whose origin is unknown, or whose modification time is after
its run's recorded end, is listed in the choices section as "origin
unknown, possibly edited". A claim whose machine checks all succeed has
status **CONSISTENT**, never PASS.

### 6.3 Evidence and origin

An evidence record points at something that already exists, so expensive
or remote work need not be redone:

- **artifact**: path, digest (4.5), size, and the run that produced it
  when known;
- **run**: produced by `cribrate launch -- <argv>` (a thin wrapper that
  records argv, commit, environment digest, start and end, and the digests
  of files written under the declared output directory at the end), by the
  emit helper (which records its own file's digest at close), or imported
  from DVC, MLflow, W&B or a Slurm job record (v0.2b);
- **source**: a DOI or arXiv id and the normalised registry response.

An evidence record says where something was computed, not that it was
computed correctly. Imported results are labelled "computed elsewhere, not
re-executed here" everywhere they appear.

### 6.4 Run accounting

Revision 1 called run accounting "the main deterministic defence against
cherry-picking", but only checked that a reason string existed. Both the
researcher and sceptic reviews showed that this is the honour system again.
**Decision**:

- **The run set is the observed set, not the agent's glob.** The tool
  compares a claim's bindings against every run it knows about in the
  project: glob matches, emit logs, `launch` records, imported tracker
  runs and the attempt ledger. Observed runs that produced the same metric
  key and are not covered by any of the claim's globs are reported: "5
  observed runs with `/test/acc` not covered by this claim".
- **Exclusions are computed, not trusted.** For every binding with
  exclusions, the tool computes the statistic with and without the
  excluded runs and tests whether the excluded runs fall disproportionately
  on the unfavourable side of the claim's `direction` (an exact
  permutation or sign test, small and deterministic). Only an exclusion
  that changes the reported value at its stated precision, or flips the
  direction, becomes a question; the rest are one line in the choices
  section with the with/without values.
- **One reason per pattern.** Reasons attach to patterns
  (`runs/explore-*`), so 140 exploratory runs do not produce 140
  boilerplate strings. A missing reason is a task for the agent, not a
  question for the human.

### 6.5 Attempts: a lower bound on the denominator

`log_attempt` and `cribrate log` append attempt records; `launch`, emit
logs and importers add observed runs. A brief says, in one line: "**at
least** 143 attempts observed under this project since <first record>;
ledger: author-controlled" (or "anchored daily", 9.5). It is never shown as
a plain "3 of 143", which would read as authoritative. An assistant that
never logs and never launches leaves no trace; the brief then says
"attempt logging not set up", not "0". Analyses done in chat and never run
as code are not counted by anything (open question 7).

### 6.6 The emit format

Experiment code in any language can append lines to `cribrate/out/*.jsonl`
(or a path set by `CRIBRATE_OUT`):

```json
{"key": "acc.test", "value": "0.9132", "run": "mixup-s3", "seed": 3, "unit": null}
```

Values are decimal strings. The helper (Python in v0.2a; R and Julia in
v0.3; `echo` works too) records a run-start line and, at exit, a run-end
line with the digest of the file so far, which is what lets a number reach
the grade *from observed run*. The `run` field is the id a binding's
`run:` names (6.1); the run-start line records the commit, so `freshness`
can compare the named run's commit rather than the file's modification
time (7.1).

### 6.7 Interoperability

**Decision: standards are export formats, not the internal format, and are
built when a named outside group asks.** The internal records stay small
so that a third-party verifier is a few hundred lines.

- **in-toto Statement v1 in a DSSE envelope**, one per claim, with
  `subject` = digests of the files covered and a cribrate predicate listing
  requirements and how each was established, provenance grades per
  number, requirements not established, choices, the attempts lower bound
  and its trust level, canary and audit rates or `"unmeasured"`, and who
  or what prepared each check. It states a process, never that the claim
  is true. Because in-toto tooling cannot verify an SSHSIG over cribrate's
  payload, export signs the DSSE pre-authentication encoding directly with
  the signer's Ed25519 key; the native SSHSIG records travel inside the
  predicate. An envelope re-signed by a pipeline identity says so.
- **RO-Crate 1.2** with the Workflow Run / Provenance Run Crate profiles
  and PROV-O terms, carrying the in-toto statements as files.
- **CRediT-compatible** recording of AI involvement through `prepared_by`.

Two additions from the landscape survey (revision 3):

- **K-Veritas alignment.** K-Veritas (arXiv 2605.08586) signs records of
  how ML results were produced, for a public registry, and its authors call
  it unfinished. Before schema 2 is frozen (v0.2b), we contact them to
  agree one in-toto predicate, or a mapping between the two, for the parts
  that overlap (subject digests, run commands, environment, signer), so
  that two incompatible attestation formats for research results do not
  appear at once. This is a conversation and a mapping table, not a build,
  so it does not wait for a requester.
- **A CODECHECK-compatible view of the brief.** CODECHECK certificates
  (what was run, by whom, how, deposited on Zenodo) are the closest human
  analogue of the brief. `cribrate brief --format codecheck` renders the
  same brief into the certificate's sections, so a CODECHECK team or a
  journal can take it as is; it is a rendering of existing records, not a
  new record type, and states plainly that the checks were machine checks
  plus the signer's decisions, not a third-party codechecker's.

---

## 7. Checks

### 7.1 What is deterministic

| Check | Establishes | Verdict from | Release |
|---|---|---|---|
| `scan` | which result-like numbers in a report have a candidate source, a nearby or stale one, or none | Parsing the report and searching artifacts (7.3) | v0.2a |
| `trace` | the number follows from the bound artifact; grade per 6.2 | The closed selector and reducer language with decimal arithmetic (7.2) | v0.2a |
| `freshness` | per named run (6.1): the run is the newest of its run family for that metric key, and its recorded commit is an ancestor of HEAD | Digest, run record and commit-graph comparison | v0.2a |
| `parity` | baseline and treatment share evaluation harness and data | Digest comparison of data files and of declared harness code at the commits of the baseline and treatment runs; when they differ, the question carries the diff | v0.2a |
| run accounting | every observed run is cited or excluded; exclusions do not change the conclusion | 6.4 | v0.2a |
| `seeds` | enough seeds, effect outside seed variance, reported value not the best of n | Arithmetic on per-seed values | v0.3 |
| `overlap` | declared train and test sets share no records | Hashing records of both sets | v0.3 |
| `replicate` | execution for stochastic claims | Sequential reruns with a stopping rule and a budget | v0.3 |
| `spot-rerun` | execution, sampled | Verifier-chosen rerun of a recorded random sample | v0.3 |
| `lean` | derivation; assumptions with a witness | Lean's kernel; replay by Comparator or SafeVerify when installed, else the built-in forbidden-construct scan (7.6) | kept; replay v0.2b |
| `command` | execution | Exit status | kept; argv; needs approval |
| `rerun` | execution | Regenerating outputs, now by stage | kept; `stage:`; needs approval |
| `rule` | analysis | Executing the registered rule; rescaling must change its verdict | kept; needs approval |
| `git-order` | protocol (author-controlled) | Commit ancestry | kept; labelled |
| `differential` | fidelity | Agreement of two implementations | kept; independence labelled (7.8) |
| `citation`, `quote` | sources | Registry lookup, including retraction status through Crossref; string match | kept; retraction v0.2b |
| `reading` | statement, derivation, … | A person reading exactly the listed text | kept |
| `mutation` | a test suite's strength | Plugin; opt-in (7.5) | v0.3 |

`parity` moved into v0.2a (researcher review): it is a cheap digest
comparison and catches the common "the agent quietly changed the eval
between runs" error, which is a validity error that happens to be
mechanically visible. Harness paths are declared (`harness: [eval/**,
data/loaders/**]`); without a declaration, the whole tree minus run
outputs is compared and summarised by file.

**Retractions in `citation`** (revision 3). The Retraction Watch database
is available through Crossref, so a retraction is a deterministic lookup
on the DOI, cached with the registry response in the source evidence
(6.3). A retracted, corrected or expression-of-concern source fails the
citation with the notice attached, as a task to the agent; if the agent
keeps the citation (to discuss the retraction, say), it becomes a question
for the person. This is
parity with sciwrite-lint and the commercial checkers, and cheap.
**Decision**: no further investment in existence checking, which is
becoming a commodity; results from outside checkers (GPTZero and similar)
may be imported as pointers that create a task, never as verdicts.

### 7.2 The trace language

The lab review showed that revision 1's trace was Python semantics with no
grammar. **Decision: a small, closed specification in v0.2a, with test
vectors for every construct.**

- **Selectors**: RFC 6901 JSON Pointer for JSON (parsed with numbers kept
  as their decimal text); `column=<name>&row=<key-column>:<value>` or
  `column=<name>&row-index=<n>` for CSV, TSV and (with the extra) Parquet;
  `cell-id=<id>/output/<n>/<mime>` then a JSON Pointer or regex group for
  notebooks, using nbformat 4.5 cell ids, never cell indexes;
  `key=<k>&run=<r>` for emit logs. NPY and HDF5 come later as plugins.
- **Globs**: as in 4.6 (case-sensitive, NFC code-point order, case
  collisions refused).
- **Groups**: from an explicit field in the record (`group: {field:
  "config.aug"}`) or a path pattern with named captures (`{group}`,
  `{seed}`). Nothing else.
- **Reducers**: `mean`, `median`, `min`, `max`, `sum`, `count`, `std`
  (sample, n − 1), and `diff` of two reduced groups. No other expressions.
- **Arithmetic**: decimal, 34 significant digits (IEEE decimal128
  context), round-half-even inside computation. `scale` is an explicit
  integer power of ten.
- **Matching**: the reported literal's own precision decides the
  comparison. The value matches when rounding it at that precision with
  the declared `rounding` (`half_up` by default, or `half_even`) gives the
  literal; `±` and ranges are compared per endpoint; an explicit
  `tolerance` is allowed and is listed as a choice. A value that matches
  only under the other rounding mode is a precision warning to the agent,
  not a failure.
- **Precision warnings, not refusals.** A selector that matches more than
  one value is refused (that is ambiguity, not imprecision). A short
  number (n=12, 3 seeds, 0.6 points) is accepted, with a precision warning
  routed to the agent when its value is likely to match by coincidence
  (for example, many candidate values in the bound file round to it). The
  revision 1 rule refusing numbers under three significant characters is
  dropped; it would have quietly dropped legitimate bindings.
- **Source run** (revision 3). A binding matches only if the value comes
  from the run its `run:` names (6.1); a selector that resolves to a file
  of a different run is a failure, not a match. *from observed run* also
  requires the artifact's digest to belong to that run's end record.
- **Decoys: a value that appears elsewhere is ambiguous** (revision 3).
  This extends the "more than one value" refusal from one selector to the
  whole project, following the decoy comparison in 2610.38691. After a
  binding matches, trace looks the reported literal up, at its own
  precision and rounding, in the same index of numeric leaves that `scan`
  builds (7.3) across the project's artifacts. If it also matches under
  another run, seed, split or metric key, the binding is **AMBIGUOUS** and
  goes back to the assistant as a task listing the alternatives ("0.913
  also appears as `/val/acc` in `mixup-s3` and as `/test/acc` in
  `mixup-s1`"). The assistant resolves it by narrowing the binding or the
  statement (naming the split, the seed set or the key), and the remaining
  alternatives are listed in the brief's choices section; the person sees
  a question only if the assistant cannot resolve it. Where so many
  candidates round to the literal that a match elsewhere is expected by
  coincidence (the same test as for short numbers above), the result is a
  precision warning instead, so that "3 seeds" does not collide with every
  3 in the project. Decoy search is limited to artifacts under the
  project's declared or observed run directories, so it stays cheap.

### 7.3 Scan

`scan` serves the cold start (2.1) and is the safety net when an agent
forgets to capture.

- **What counts as result-like**, by default: numbers in abstract, results,
  discussion and conclusion sections, tables and figure captions, and
  anywhere a number has decimals, `%` or `±`. Excluded by default: integer
  years 1900 to 2100, references to equations, sections, figures and
  tables, numbers inside citations and code spans, and integers in
  "n = …" or "… seeds" patterns (shown as context, not flagged). All of it
  is configurable, and `--all` shows everything.
- **Search for a source** (cold start, no bindings): every numeric leaf in
  the artifacts under `--against` (JSON, CSV, TSV, Parquet with the extra,
  emit JSONL, notebook outputs) is compared using the report's rounding at
  scales 1 and 100. Results: **MATCH** (file and key; "ambiguous: k
  candidates" when several), **STALE** (matches only in a file that has a
  newer sibling in the same run family with a different value), **NEAR**
  (nearest candidate within 5% relative, shown), **NO SOURCE**. Derived
  values (differences of two matched means) are tried for numbers next to
  "improves", "gain", "over", "vs". A search match is a candidate, never
  better than *matches file*.
- **Routing.** In a registered project, scan output is a task list for the
  agent: bind, fix, or mark "not a result". The human sees numbers the
  agent tried and failed to bind, plus counts of the rest, and a random
  sample of numbers the agent marked "not a result" (8.4).
- **Measured precision.** scan's false-positive rate (flagged numbers the
  owner judged not results) is measured on cribrate's own reports and the
  owner's corpus before the inbox shows an untraced count, published in
  the README, and then tracked per project against the noise budget.
- **LaTeX** (v0.2b): numbers in text and tables, `\cite` keys resolved
  through the `.bib` file, optional `\crnum{key}` macros for explicit
  binding.

### 7.4 Real research code

- **Expensive runs** (hours to GPU-days): never re-executed by default.
  `rerun` works by stage (`stage: eval, from: checkpoints/`), reading DVC
  stages where they exist. The brief says "training not re-run".
  `spot-rerun` (v0.3) samples 1 in k CONSISTENT claims with a seeded draw
  recorded in the result; the rerun is queued under a budget (local, or
  `--submit slurm`) and lands later as an ordinary result. A disagreement
  beyond tolerance makes earlier signatures lapse with the reason.
- **Stochastic results** (v0.3): `replicate` takes `seeds`, `statistic`,
  the claimed inequality and `alpha`, stops early when a bootstrap interval
  or a sequential test settles it, and is capped by `budget`. A reported
  value above the 90th percentile of the seed distribution is flagged as
  possibly best-of-n. Tolerances are agent choices and appear in the
  choices section.
- **Notebooks**: cell outputs are artifacts addressed by cell id;
  re-execution (v0.3) goes through `nbclient` on a named cell range in a
  scratch copy. Markdown cells are scanned like any report.
- **R and Julia**: `launcher: ["Rscript"]` or `["julia","--project"]`,
  lockfiles in the `env` digest, emit helpers in v0.3.

### 7.5 Mutation

The outside assessment's headline question was an equivalent mutant.
**Decision: mutation is an opt-in plugin (v0.3), off by default, never the
headline**, with four filters before any question exists: coverage (only
lines executed by the claim's entry points), trivial equivalence (equal
normalised AST or bytecode), output equivalence (same outputs on recorded
and bounded property-generated inputs; counted as "probably equivalent"
and not asked), and sampling (at most 25 per claim, stratified by function,
seed recorded). Survivors are grouped one question per function, and the
class's precision is published per project.

### 7.6 How checks are checked

Kept from v1: rules must change verdict under rescaling; differential
inputs must include at least five with different answers; quotations must
be long enough; Lean scans for forbidden constructs.

New:

- **AI-written tests** are labelled **"strength unmeasured"** wherever
  they appear, until mutation is available for the language and the test
  kills at least one non-equivalent mutant. They are not silently admitted
  as evidence of anything beyond "this test exists and passed".
- **Frozen checks** (v0.2b). A check, tolerance, selector, binding or
  exclusion changed after a result for the same claim exists is marked
  *changed after results*, with the diff, in the choices section. Under
  `--strict` and in lab policy it blocks signing until a human
  acknowledges it.
- **Questions resolved by the author.** When a question was visible to the
  agent through `list_questions` and then disappeared because of an agent
  change, the disappearance is recorded with the diff and listed in the
  choices section ("3 questions resolved by the agent after it read them").
  Fixing is still encouraged; it is just not invisible.
- **Choices are surfaced, not hidden.** Every tolerance, narrowing,
  exclusion, skipped requirement, "not a result" mark and proposed
  requirement is listed first on the brief.
- **Lean: use the community checkers, keep ours as a fallback** (revision
  3, v0.2b). When Comparator or SafeVerify is installed, `lean` calls it to
  replay the proof in a fresh environment and reject `sorry`, extra axioms
  and `native_decide`, and the result records which checker and version
  gave the verdict. This also delivers the independent kernel replay the
  README lists as not built. The built-in forbidden-construct scan remains
  for machines without them, and a **conformance test** runs both on a
  shared set of bad proofs: the built-in scan must reject everything they
  reject, and any case where it does not is a release blocker. Maintaining
  a rival checker is not a goal; the scan exists so that `lean` works with
  no extra install.

### 7.7 Execution approval

The lab review identified a privilege escalation: through MCP, cribrate
would run agent-written argv as the user, outside the assistant's own
sandbox and permission prompts. **Decision: trust on first use, as
`direnv allow` does.**

- An executing check specification (command, rerun, rule, replicate,
  plugin invocation) that is new or changed has status **NEEDS APPROVAL**.
- `cribrate allow CLAIM` (human only; not on MCP) shows the exact argv,
  launcher, environment and working directory, and records an `approval`
  bound to the digest of the check specification. Any change to the
  specification needs a new approval.
- Through MCP, only approved specifications execute (5.2). A human running
  `cribrate run` in their own shell runs what they choose; an assistant
  running `cribrate run` through its own shell tool is inside its own
  sandbox and permission prompts, which is the point.
- Approvals are stored outside the workspace (4.3). An unsandboxed
  assistant could forge one; such an assistant could also run the command
  itself, so the approval adds nothing to defend and removes the escalation
  for the sandboxed case.

### 7.8 Independence of second implementations

v1's `independent:` is a declaration. **Decision: record how the reference
was produced and label it honestly**, rather than pretend to verify
independence. `cribrate seal CLAIM` (v0.3) writes a bundle with the
statement, the relevant paragraph and the I/O signature only; the reference
records the bundle digest and `prepared_by`, including model family; the
runner checks that no substantial fragment of the candidate source appears
in the bundle.

Labels: **isolated** (a runner spawned the second implementer in a
separate workspace whose only inputs were the bundle), **sealed** (bundle
recorded, session not isolated by the tool), **declared** (text only).
**Decision (resolving revision 1's open question 10)**: the label always
shows the model families of both implementations, and only an *isolated*
reimplementation by a *different* model family is called "independent
recomputation" in exports. Same-family isolated work is "isolated,
same model family".

### 7.9 The adversary: where AI helps with validity

The sceptic review's strongest argument was that the expert's judgment
time goes mostly to validity, and revision 1 gave AI no role there. The
non-goal stands: a model's silence is never evidence. But a model can
produce *checkable attacks*. **Decision (v0.2b, opt-in per claim; default
on for publish scope once it has been used daily)**:

- `cribrate adversary CLAIM` writes a read-only bundle (statement, report,
  artifact manifest, code paths, the claim's "not established" list) and a
  prompt for a separate session, ideally from a different model family.
- The adversary earns a place only by submitting, through `submit_attack`,
  an artifact a tool can check: a failing test, a train/test overlap with
  record ids, a baseline rerun specification that closes the gap, a metric
  implementation that disagrees with the prose definition on given inputs,
  a seed range in which the effect vanishes. Each becomes a check (needing
  approval if it executes, 7.7) or a question with the evidence attached.
- The brief records "adversary: 3 attacks tried, 1 succeeded (model
  family X, session launched by cribrate / declared)". It also says, in
  the same line, that **attacks that failed establish nothing**. No count
  of failed attacks is used anywhere as evidence.
- The author agent can call `submit_attack` too. Attack records carry
  `prepared_by`, and attacks from the author's own session and model are
  labelled as such, exactly as with independence.

### 7.10 Plugin model (v0.3)

A check type is an executable `cribrate-check-<type>` on PATH or declared
in configuration. It reads a JSON request on stdin (spec, input manifest
with digests, scratch directory, budget) and writes a JSON result on
stdout. The core validates the request against the plugin's declared
manifest, caps what the result can establish to that manifest, records the
plugin's digest and version in `env`, requires approval to run it (7.7),
and runs it under the same timeout and environment rules as any command.
Built-in checks move behind the same protocol before it is frozen, and it
is frozen only after one external check is written against it.

---

## 8. The human's queue

### 8.1 The inbox across projects

`cribrate projects add .` registers a project in the per-user registry
(4.3) and writes nothing into the repository. The inbox is the default
screen, grouped by project, then thread or report, with claims folded
inside:

```
mixup-ablate
  report 2026-12-07 (thread ablations)   9 claims  7 from run, 1 matches file   1 FAIL (agent, waiting 2h)
                                         1 NEEDS YOU: excluded run flips the sign (est. 2 min)
  report 2026-12-06                      accepted yesterday
paper-draft
  sec4 rewrite                           5 claims  CONSISTENT   2 numbers marked "not a result"   [a]ccept
lean-bound
  main-ineq                              NEEDS YOU: read statement, 2 truncated-subtraction sites (est. 5 min)
survey-llm
  thread lit-review                      2 tasks waiting 30h   [p]rompt  [k]ill
(3 threads killed, 11 reports unchanged since yesterday)   Next: 2 questions, est. 7 min
```

**Statuses shown** are four: **FAIL** (something the agent must fix; shown
with whether it is a detection or a check that could not run, which is
never counted as a detection), **NEEDS YOU**, **CONSISTENT**, **SIGNED**.
Details (lapsed after a change, TOO-NEW, NEEDS APPROVAL, which grade) are
one keystroke away. Time estimates are labelled "est." until `audit
--stats` has at least 20 timings for the question class; then the measured
median is shown instead.

### 8.2 The human's verbs

- **accept** (`a`, internal scope): "good enough to build on". One
  keystroke per report. No brief is required when the report has no FAIL
  and no NEEDS YOU; otherwise the open items are shown in one line and
  accepting records them as "accepted with N open". An accept is a
  `decision` record, unauthenticated unless the user has a key (9.2), and
  is **not a signature**: it is never exported as an attestation.
- **kill** (`k`): stop a thread. Its open tasks are cancelled, its reports
  leave the inbox, and the decision is reversible (`kill --undo`).
- **answer** a question (`enter`), with the fitting pair of answers plus
  `unsure`. The answer that lets a check pass requires a written reason, as
  in v1. Answering "matters" creates a task for the agent.
- **sign** (publish scope): opens the brief, requires ticking each "not
  established" item and confirming each deduplicated answer (8.4), and
  signs with a key when one exists (9.2).
- **allow**: approve an executing check specification (7.7).

### 8.3 Ranking

**Decision: a fixed, explainable order whose inputs never come from the
author agent.** The sceptic review's Goodhart argument is accepted: the
party being reviewed must not control what reaches the reviewer first.

- Inputs: claim structure (requirements inferred from bindings, number of
  numbers only *matches file*, exclusions that matter), scope (reports in
  threads the human tagged as publication-bound come first), the human's
  own tags on projects and threads, and measured question-class timings.
  `author_importance` is displayed but has no weight.
- v0.2 order: questions the agent cannot fix, ordered by human tag, then
  by estimated minutes; then stale returned tasks; then reports ready to
  accept. FAILs that are fresh agent tasks are a count per report.
- v0.3: within questions, `P(matters | class)` estimated from the human's
  own answer history, with a weak prior, explainable in one line.

`--budget 20m` fills the budget greedily in that order.

### 8.4 Keeping questions high-signal

- **Per-claim budget**: at most 3 questions per claim per session; the rest
  are counted.
- **Agent first**: anything the agent can fix is a task before it is a
  question (principle 11).
- **Deduplication with context.** Questions with the same text at issue
  (same code digest, quotation and source, definition) are asked once.
  Every affected brief says "answered once, in the context of claim X"; at
  publish scope the signer confirms the answer for each claim, one
  keystroke each, after seeing that claim's context.
- **Class demotion**: when fewer than about 10% of the last 50 questions of
  a class were answered "matters", the class becomes a count. **A random 1
  in 10 of demoted and suppressed items is still shown**, marked as a
  sample, so demotion cannot hide a class entirely. Demotion is per class
  and per author (agent and model family), so a pipeline cannot shape its
  errors into a class another author made quiet.
- **"Not a result" sampling**: numbers the agent marked as not results are
  counted on the report row, listed in the choices section, and sampled
  into the queue at the same 1 in 10.

### 8.5 Question types

Each question is one point with the text at issue: a number the agent could
not bind; a recomputed value differing only within rounding; "reported
value looks like the best of 5 seeds; the text says mean"; an exclusion
that changes the conclusion, with both values; a harness diff between
baseline and treatment runs; a quotation and the attribution it is used
for; a Lean statement reading with convention sites flagged; a metric
definition in code next to the prose describing it; an adversary's
successful attack; a check changed after results, with the diff; a
surviving non-equivalent mutant (v0.3).

### 8.6 The brief

One page. Sections with nothing in them collapse to nothing, so a clean
claim's brief is about five lines. In this order:

1. The statement, the report it came from, and who or what prepared it.
2. **Choices the assistant made**: tolerances, narrowings, exclusions with
   computed with/without values, observed runs not covered, numbers marked
   "not a result", artifacts of unknown origin, questions resolved by the
   agent after reading them, checks changed after results, proposed
   requirements. Closing line, always: "Only choices the tool can see are
   listed; choices made inside code or in chat are not."
3. **Numbers by provenance depth**: each number with its grade (6.2).
4. **What nothing established**: generated per claim from its structure,
   not a fixed list. Examples: "numbers not shown to come from code" (only
   *matches file*); "no leakage check run" (train and test declared, no
   `overlap`); "baseline tuning budget not compared" (a `diff` against a
   baseline group with no parity on configs); "metric code not compared
   with its prose definition"; "training not re-run"; "independence:
   declared". At publish scope each item must be ticked individually; there
   is no "acknowledge all".
5. **Adversary**, when used (7.9).
6. What machines established, per requirement, and how.
7. What the signer decided, and which human records are authenticated
   (9.2). Unauthenticated records are labelled as such; their channel and
   circumstances are not shown as facts.
8. Attempts: the lower-bound line with its trust level (6.5).
9. Measurement: question and scan precision for this project, canary
   catch rate and audit agreement with counts and intervals, or
   "unmeasured" / "too few to estimate".
10. **AI involvement** (revision 3), written to be pasted into a venue's
    disclosure: which agent and model family prepared the claim and each
    check, binding, test, witness and reference implementation
    (`prepared_by`); which items a person wrote or changed; what the
    signer decided, item by item; and the external timestamp of the
    signature and any registration (9.5), or "not anchored". It is built
    only from records, never from the agent's own description of its
    work.

The AI-involvement section follows the NeurIPS 2026 position track's
request for an audit trail from authors with significant AI involvement,
and the venue policies that make a named person responsible (ICLR 2026,
Springer Nature; landscape.md, section 2.3). No venue yet asks for
claim-level provenance; this is the cheapest way to be ready if one does.
It can be exported alone (`cribrate brief --ai-involvement`).

### 8.7 Canaries

**Decision (changed in revision 2): canaries are opt-in for a solo user and
on by policy in labs, and no claim is made that they measure attention
until they pass a distinguishability test.** Both the researcher and the
sceptic reviews showed that revision 1's mechanically generated canaries
would be easy to spot, and at 5% of a solo user's questions would take
months to estimate anything. For the solo user, attention is measured
instead by the planted errors and manual-first sample of the pilot (10.2).

When enabled (v0.3):

- **Drawn from real errors**: the user's own past real errors and the
  retrospective corpus (10.3), re-presented in real question classes, not
  synthetic shifts that the machine itself would have flagged.
- **Injected at display time only.** `list_questions` returns the human's
  real queue exactly; canaries never pass through the agent surface, so the
  agent can neither spot them as missing nor fix them. Outcomes are logged
  in the user's store, outside any project.
- **Distinguishability test first**: before canary rates are printed as a
  measure of attention, a model asked to separate canaries from real
  questions in the same classes must score near chance on a held-out set;
  the test result is printed beside the rate.
- **Reported with an exact interval**, and "too few canaries to estimate"
  below 20 canaries per class.

In lab policy a low catch rate can block signing or downgrade signatures to
internal only; in solo mode it is printed, not enforced.

### 8.8 Signing and delegation

- `cribrate sign CLAIM` signs the digest of the brief's canonical text and
  the record ids it lists; any change lapses the signature and says which.
- Scopes: `internal` exists for labs that want signed internal decisions;
  for solo users, `accept` covers internal use. `publish` may require two
  signers and a statement reading by lab policy.
- **Delegation**: `cribrate ask CLAIM#N --to <name>` routes a question to
  another enrolled person; their answer is their record. The brief shows
  who answered each question. Delegation never transfers the signature.
- Throughput caps (lab policy): above N publication signatures per signer
  per week, a second signer is required.

---

## 9. Trust and identity

### 9.1 What a signature means

**Decision (reworded in revision 2): the signature statement separates
what the tool can show from what the signer asserts.** The brief and every
export print it in these words:

> *Shown by the tool*: the records with these ids were present, with these
> statuses and provenance grades, for files with these digests; the
> signer's key <fingerprint> signed this digest of the brief's text (or:
> no key, typed name only).
>
> *Asserted by the signer, not shown by the tool*: that I read this brief;
> that I answered the listed questions myself; that I considered each
> listed "not established" item and accept that it was not established.

It does not mean the claim is true, and it does not prove attention.
Planted-error recall, audits and (where they pass the distinguishability
test) canaries are what give it a measured meaning over time.

### 9.2 Authenticated and unauthenticated human records

The sceptic review's first point is accepted in full: any assistant with
write access to the store can drop a JSON answer, accept or signature
record with the owner's name, and with any channel or timing fields it
likes. The MCP omission and the CLI's behaviour stop only the polite paths.
**Decision**:

- **Authenticated** records are signed with a key that an unattended
  process cannot use. Three levels, labelled distinctly because only the
  first is verifiable from the signature itself:
  - **touch-attested**: a FIDO key (`sk-ssh-ed25519@openssh.com`) whose
    signature carries the user-presence flag. Verifiable by any reader.
    Optional in v0.2b on all three platforms.
  - **key, confirmation declared**: an Ed25519 key the signer says
    requires per-use confirmation (an ssh-agent key added with `ssh-add
    -c`, or a passphrase key not held in an agent). The tool cannot verify
    how the key was protected, and says so. Windows OpenSSH agent support
    for confirmation must be tested before it is offered there.
  - **key**: any other key file. Proves the key was used, not by whom.
- **Unauthenticated** records are everything else, including typed names.
  The brief and inbox print, for each: "unauthenticated: any process with
  write access to this store could have written this record, including
  the assistant". Session circumstances (PTY, agent markers) are shown
  only under that label, never as facts.
- **Defaults**: `sign` uses a key whenever one is configured, and `cribrate
  init-identity` offers to set up a FIDO or confirm-required key. `accept`
  and `answer` stay one keystroke: by default they are signed with a plain
  key if one is loaded without confirmation, and are otherwise
  unauthenticated and labelled. A user or lab policy can require the
  confirm or touch key for them too (open question 10).
- **No refusals on heuristics.** Revision 1 refused when stdin was not a
  TTY or agent environment variables were set. The lab review showed this
  refuses real humans in IDE terminals and Claude Code's `!` prefix, while
  agents in Cursor and Antigravity often have a real PTY. The refusals are
  removed; the circumstances are recorded (4.4) and labelled as above.
- **Test**: the suite includes a simulated agent that writes a forged
  answer record and a forged accept directly into the store; the test
  asserts that the brief and inbox label both unauthenticated and that a
  publish-scope signature cannot be made over the forged answer without
  the signer seeing that label.

### 9.3 Threat model

| Threat | Likelihood | What v2 does | What remains |
|---|---|---|---|
| Hurried, honest expert accepts or signs by habit at volume | Highest | One-keystroke accept for internal work so signing stays rare; CONSISTENT not PASS; provenance grades; claim-specific "not established" ticked item by item; question budget; demotion with samples; planted errors in the pilot; canaries in labs; audits | A careful-looking rubber stamp is still possible; it becomes visible in rates, not prevented |
| Author agent writes artifacts to match its prose | High | Provenance grades: only *from observed run* or *recomputed* rule out a hand-written file; "numbers not shown to come from code" first in "not established" | Code that computes the wrong thing, from an observed run |
| Author agent shapes the queue (weak checks, tolerances, globs that hide runs, low importance, fixing questions away) | High | No author input to ranking; observed run set; computed exclusion sensitivity; frozen checks; questions resolved after reading are listed; demotion per author with samples; "not a result" sampled; check-of-checks | Choices made inside code or in chat; checks that pass vacuity tests but are still weak |
| Agent-written command escapes the assistant's sandbox through cribrate | Moderate | Trust-on-first-use approval bound to the specification digest; `--exec approved` default; approvals stored outside the workspace | An unsandboxed agent can forge an approval, but could also run the command itself |
| Assistant forges a human record by writing a file | Moderate, rising with integration | Store outside the workspace; authenticated vs unauthenticated labels; forged-record test | An unsandboxed assistant can write unauthenticated records; they are labelled, not prevented |
| Assistant runs `answer`, `accept` or `sign` through the shell | Moderate | No MCP tool; hook as a speed bump; signing with a touch or confirm-required key | Unauthenticated records made this way are labelled, not prevented |
| Author misrepresents to readers (edited history, back-dated registration, own signer list) | Moderate | Reader's signer set is authoritative; `git-order` labelled author-controlled; external anchoring (9.5) | An author who controls everything before the first external anchor |
| Mixed versions corrupt records across machines or pipelines | Moderate | TOO-NEW instead of corrupt; extensions only in `body.ext`; pinned versions in assistant configs | Very old readers that predate the policy |
| Key theft | Low | Hardware keys optional; signatures bound to a namespace | Software keys are as weak as the machine |
| One person enrolling under two names | Low | Out of band (ORCID binding, organisational CA) | Not solved by this tool |

The honest summary: **same-machine tampering is not prevented. v2 removes
the common paths from the agent surface, makes forgeable records say so on
the page the reader trusts, and offers one channel (a FIDO touch) that a
reader can verify.**

### 9.4 Identity and keys

- v0.2a: typed name by default, labelled unauthenticated; existing SSH
  signing (Ed25519, `SSHSIG` namespace `cribrate-record-v1`, verified in
  pure Python), tested on Windows OpenSSH.
- v0.2b: FIDO keys (`ssh-keygen -Y sign` with an `sk` key) on Linux,
  macOS and Windows as the one attested channel; confirm-required keys;
  `sign` defaults to a key when one exists.
- When a requester exists: ORCID binding (key fingerprint published on the
  ORCID record or in a signed deposit); Sigstore keyless signing for CI and
  pipeline identities; organisational identity through an SSH certificate
  authority. The in-repo `signers` file stays the author's statement,
  never the reader's authority.

Keys are read from the user's SSH directory or agent on every platform. The
private key is never stored by cribrate.

### 9.5 External anchoring

Pre-registration through `git-order` proves nothing to an outsider when the
author controls git. `cribrate register CLAIM` freezes the statement, rule
and pinned code digests and obtains an external timestamp (RFC 3161 or a
transparency-log entry). The attempt ledger's Merkle root (4.3) can be
anchored the same way daily, so later insertions and deletions relative to
an anchored root are detectable; omissions at the time are not. Without an
anchor the brief says "order: author-controlled history". Built when a
requester exists (section 11).

---

## 10. Evaluation plan

The tool's central claim is a measured one. Every number will be published
with its count and an exact confidence interval, including unflattering
ones.

### 10.1 What is logged automatically

Per human record: question class, answer, time on screen (local, aggregate
only). Per report: time from ingest to accept or kill, questions shown and
suppressed, tasks returned and how long they waited, scan flags and the
owner's "not a result" corrections. `cribrate audit --stats` prints
question precision by class, scan precision, minutes per report and per
signed claim, task waiting times and audit agreement. Nothing is sent
anywhere.

### 10.2 The pilot: manual-first sample plus planted errors

Revision 1 randomised half of all claims into a manual arm timed with a
stopwatch for four weeks. The researcher review was right that the owner
would abandon it; the sceptic review was right that it had no ground
truth, counted tool findings as manual misses, and could not show "no loss
in errors caught". **Decision: a within-report design on a sample, with
planted errors, pre-registered.**

**Entry.** Every report ingested or scanned in registered projects during
the window enters automatically; the owner does not choose. `cribrate
study` draws with a recorded seed.

**Manual-first sample (about 1 report in 5).** The owner reviews the raw
report first, timed by `cribrate study time`, and records what they found.
Then the tool's findings are revealed and the owner decides as usual. Per
sampled report this gives: what the human alone found, what the tool found
that the human missed, what the human found that the tool missed, and
human-alone minutes. There is no arm-to-arm difficulty imbalance, because
both are measured on the same report.

**Planted errors.** A planting script, configured once and then not read by
the owner, modifies copies of a pre-registered fraction of reports (about
1 in 8, in both sampled and unsampled reports) from a fixed catalogue, and
seals the key in the store until unblinding:

- mechanical classes the tool should catch: a number changed beyond
  rounding, a stale run cited, a run dropped from a mean, an evaluation
  script changed between baseline and treatment, a real value from the
  wrong run, split or metric (the dominant class in 2610.38691);
- validity classes the tool cannot catch: test rows leaked into training,
  a baseline given a smaller tuning budget, a metric implementation that
  differs from its prose definition, a mean reported over a cherry-picked
  seed range, a hardcoded result or a shell implementation behind a
  claimed method (two of ReAgent's static classes, arXiv 2609.22111).
  These are produced by a separate model session from the catalogue, so
  the owner does not see how they were made.

Where a collaborator is available, they hold the planting configuration
and key instead of the script; the owner-run version is weaker and
reported as such. Tasks generated by planted reports go to a sink, not to
real agents, and planted reports cannot be accepted into real threads.

**Pre-registered before the pilot starts** (as a cribrate-registered
claim):

- Headline: recall of planted errors per class, (a) human alone on the
  manual-first sample, (b) human plus tool on all reports, with exact
  intervals.
- Non-inferiority margin: recall with the tool must not be lower than
  human-alone recall by more than 10 percentage points, overall and on the
  validity classes separately.
- Minutes: tool-flow minutes per report on unsampled reports against
  human-alone minutes on sampled reports. This comparison is weaker
  (different reports, and the owner knows a sampled report is being
  timed), and is reported as weaker.
- Size: at least 40 planted errors, at least 15 in validity classes, and
  at least 30 manual-first reports; the pilot runs until these are
  reached.

**Honest limits.** One subject, the designer, who knows planted errors
exist. A 40-error pilot cannot establish non-inferiority with a 10-point
margin at conventional confidence; it can detect a large loss. So:

**Decision rule, written now.** The pilot can stop the design; it cannot
certify it. v0.3 work stops and the design is revisited if any of these
holds: the tool flow is not faster per report; the point estimate of
recall with the tool is more than 10 points below human-alone recall on
validity classes (the automation-bias failure); question precision is
below one in three; scan precision is below one in two. Passing means
"continue to an outside user", reported as a pilot, never as evidence that
the signature keeps its meaning.

### 10.3 Retrospective corpus

Kept from design-v1: 20 to 40 documented errors (this project's own
corrected numbers and wrong citations, public corrections of AI-assisted
work, a lab partner's past pipeline errors), checks configured by someone
who does not know the error, with matched clean controls. Detections and
false questions reported by requirement. The corpus also supplies canaries
(8.7) and planting templates.

**Public material added to the corpus** (revision 3), each used under its
licence and reported separately from the owner's own errors:

- the hand-labelled numerical claims of 2610.38691, with their agent
  outputs and code (github.com/mos3b-faqeeh/agent-integrity-analysis);
- the Study Contracts mutation pairs (2610.11754);
- the NeurIPS 2025 hallucinated-citation set (2602.05930), for `citation`;
- the audited AI Scientist v2 and Agent Laboratory traces of Luo et al.
  (2509.08713);
- ReAgent's 96 audited AutoSOTA repositories (2609.22111), if its authors
  release them as announced.

Availability of each has not yet been checked; one that is not public is
dropped, and the drop is recorded.

**An LLM-verifier baseline arm.** **Decision**: on the retrospective
corpus, a model verifier runs next to cribrate on the same items and is
reported alongside it, with the same counts and intervals. It is
configured blind (by someone who does not know the errors, from a prompt
fixed before the run), given the report and the artifacts, and asked for
each number and citation whether it is supported. Both systems are scored
on errors caught, false flags, and the expert minutes needed to act on
their output. Without this arm, "tools decide, models do not" is a
principle, not a measured result; 2610.38691 and ReAgent suggest the gap
is large, but on other systems and other data. If the model arm matches
cribrate at lower setup cost on the owner's errors, that is reported, and
section 1's thesis is revisited.

### 10.4 Audits

- The draw is recorded and cannot be redrawn silently; a redraw is itself
  a record shown in the rate.
- Committed draws (when a requester exists): `H(beacon round value ||
  claim-set digest) mod n`, with the public beacon round named in advance.
- An audit is **independent** only when the auditor is a different
  identity from the signer; self-audits are reported separately.
- Agreement per signer and per requirement with Clopper-Pearson bounds.
  What small numbers can show: 14 of 14 gives a one-sided 95% lower bound
  of about 0.81; the two-sided 95% interval's lower bound is about 0.77,
  and 17 of 17 is needed for it to exceed 0.80. Reports state which bound
  is used (two-sided by default).

### 10.5 cribrate on cribrate

cribrate's own engineering claims ("digests are identical across Windows
and Linux checkouts", "the inbox renders in under a second for 50
projects", "scan's false-positive rate on our reports is x") are captured,
checked and signed with cribrate, and the briefs are published in the
repository. **This is a demonstration of the workflow, not evidence that
the tool catches errors**, and is labelled that way; it does not answer
the "unproven" criticism. The planted-error pilot and an outside user do.

### 10.6 One outside user

Before 1.0, at least one outside group uses it on real work, and their
measured time and catches are published, whatever they are. **Decision
(revision 3)**: the first outside user is a lab running pipelines or a
reproducibility team, not another individual researcher. The payer
analysis puts willingness to pay with labs, the retrospective corpus needs
their past errors, and CODECHECK's experience (few requests from authors
without a venue asking) suggests individual demand stays low until venues
ask. A researcher using AI with Lean remains the second choice.

---

## 11. Roadmap

**Decision (changed in revision 2): v0.2 is split.** Revision 1's twelve
workstreams meant nothing would be tested in use until everything was
built, and would have frozen schema and storage before scan and trace
showed which records are needed. All three reviews asked for the split.

### v0.2a: value on day one (target: weeks, then daily use)

1. **Cold-start `scan`** of markdown reports against artifact directories
   (JSON, CSV, TSV, emit JSONL; Parquet with the extra), writing nothing
   unless `--save`. The README's first example. scan precision measured on
   our own reports before the untraced count ships in the inbox.
2. **Encoding and digests** (4.5) with vectors; explicit UTF-8 I/O; argv
   commands, `launcher:` and `proc.py`; CI on Linux, Windows and macOS with
   the cross-checkout digest test and `conda run`/`pixi run` on Windows.
3. **Capture**: fenced-block ingest with id write-back, reports and
   threads, `record_claim`, claim ULIDs and supersession, re-ingest of
   rewritten reports.
4. **Checks without execution**: `trace` with the closed language and
   provenance grades, the Python emit helper and `cribrate launch` (so
   *from observed run* exists from the start), `run:` on every binding and
   the decoy rule (7.2), `freshness` per named run, `parity` with
   the harness diff, run accounting over the observed set with computed
   exclusion sensitivity and per-pattern reasons.
5. **Inbox** grouped by project and report, four statuses, `accept`,
   `kill`, answering questions, collapsed briefs, estimates labelled.
6. **Tasks to agents**: task records, `tasks --prompt`, waiting age, the
   session-start instruction.
7. **MCP** on the official SDK extra with `scan_report`, `ingest_report`,
   `record_claim`, `run_checks` (jobs, non-executing checks only in
   v0.2a), `get_status`, `list_questions`, `list_tasks`, `close_task`;
   explicit project resolution; binary stdio.
8. **Install** at user level for Claude Code and Codex, AGENTS.md text,
   dry-run diffs, pinned versions.
9. **Store**: outside the repository, `CRIBRATE_STORE`, lock-free layout,
   origin with `project_id`; TOO-NEW handling.
10. **Honest labels**: unauthenticated human records labelled; the forged
    record test; no heuristic refusals.
11. **`cribrate study`** with the manual-first sample and the planting
    script.

The pilot (10.2) starts when v0.2a is in daily use.

### v0.2b: correctness and reach (in parallel with the pilot)

These are correctness and safety work, so they proceed during the pilot
rather than waiting for it: execution approval (`allow`) and executing
checks through MCP; `log_attempt`, `attach_evidence`, `get_brief`;
importers for DVC, MLflow and W&B with digests at run end; the remaining
`agents install` targets (Cursor, Gemini CLI, Antigravity, Copilot) and
the session-start hook for Claude Code; LaTeX scan; notebook selectors by
cell id; frozen checks; FIDO and confirm-required keys with `sign`
defaulting to a key; claim-specific "not established" ticking at publish
scope and deduplicated-answer confirmation; the adversary (7.9);
`cribrate sync` to a git remote for several machines; `--events jsonl`
with the summary event; the second-language verifier passing the vectors;
Comparator or SafeVerify replay in `lean` with the conformance test
against the built-in scan (7.6); the retraction lookup in `citation`
(7.1); the AI-involvement section of the brief (8.6) and its CODECHECK
view (6.7); the K-Veritas predicate conversation; then schema 2 frozen.

### v0.3: research code and question quality (conditional on the pilot)

Started only if the pilot's decision rule does not fire. `seeds`,
`overlap`, `replicate`, `spot-rerun` with local and Slurm adapters;
notebook execution; R and Julia emit helpers; the plugin protocol with
built-ins behind it; the mutation plugin with its four filters; learned
ranking priors and per-author class demotion; canaries with the
distinguishability test; `seal` and independence labels; `digest` for lab
notes.

Two items added in revision 3:

- **Lean statement reading with definitional-closure extraction.** For
  formal work, whether the statement says what the prose claims is the
  residual no kernel settles. Compiled-but-unfaithful formalisation is now
  measured, and automatic detection of misformalisation reaches an F1 of
  only 0.29 to 0.52 (landscape.md, section 3.2), while Harmonic, Axiom and
  Math Inc. produce Lean at scale. The item: extract the statement with
  the closure of the definitions it depends on that are not in Mathlib,
  flag convention sites (division by zero, natural-number subtraction,
  coercions, `Finset` versus `Set`), and queue exactly that text for a
  person's reading. If the pilot shows trace is not where the owner's time
  goes (open question 11), this item moves ahead of the rest of v0.3.
- **Importers for evidence links produced by agent platforms**: Kosmos
  (Edison) conclusion links, Science One chains of evidence, and AI
  Scientist and Agent Laboratory run logs. Each importer turns the
  platform's links into claims and bindings that cribrate's checks then
  test; an imported link is labelled "link asserted by <platform>" and is
  never itself evidence. This turns a platform's built-in audit from a
  rival into a source of claims (12.1). Each importer starts when its
  output format is public and stable, and is dropped if it is not.

### When a named outside group asks

Each of these starts only with a requester, recorded in the roadmap by
name: in-toto/DSSE and RO-Crate export and `verify --crate`; external
anchoring for registrations and the ledger; committed beacon draws; ORCID
binding; Sigstore keyless; a CI action posting the brief; a minimal
declarative gate for pipelines (`require: [...]`, `on_fail: return`, no
roles); a shared HTTP store; team queues; public verification pages; a
standalone `verify` binary.

**Decision on the gate**: design-v1 cut the policy engine; the lab memo
needs a gate. A gate with only `require` and `on_fail` is a filter on
existing statuses, not a policy engine. Roles, assignments and workflows
stay out.

### 1.0

When the spec has a second implementation, one external check plugin
exists, one outside group has used it on real work and the results are
published, and the format has been stable for six months.

### Value and sustainability

Summarised from landscape.md, section 7, where the reasoning, comparables
and sources are; the probabilities there are one person's judgement, not
market data. No mandate requiring verification of AI-assisted research is
in force, close conceptual work appeared in the last six months (1a), and
the moat is method and format, which can be copied.

- **A. Niche open-source tool** (judged about 55-70% likely): hundreds to
  low thousands of users, small grants; equity value about zero, value
  reputational and in influence on standards.
- **B. Standard with a foundation** (about 15-30%): the record format is
  adopted by at least one venue or journal, one AI-scientist lab and an
  archive such as Zenodo or OSF; a few million dollars a year, mostly
  philanthropic or public, on the pattern of the Center for Open Science
  and the Lean FRO.
- **C. Venture-scale company** (about 5-15%): paying lab or pharma seats
  and a hosted trust layer. It needs paying labs and a mandate that names
  machine-checkable verification; neither exists today.

**Decision**: plan for B and keep the option on C. Concretely: publish the
method and the evaluation with its LLM-verifier arm (10.3); apply for
foundation or public funding (candidates named in the survey: the Genesis
Mission platform-tools call, Arnold Ventures, Sloan); court one
AI-scientist lab and one venue, which is also the first outside user
(10.6). The hosted layer is not built before outside producers exist
(4.1); Neptune's shutdown in March 2026 is a reminder that hosted
provenance can disappear, which is one more reason the records live in the
repository. What would move the plan up or down is listed in landscape.md,
section 7.4, and the platform threats in 12.1.

### Non-goals

- Judging whether a claim is true, new, important or the right claim.
- Model reviewers whose silence counts as evidence. A model's output is
  welcome only as something a tool can check (7.9).
- A sandbox of our own. Untrusted repositories are verified without
  execution, or run in a container the user chooses.
- A single score, badge or "verified" mark.
- An experiment tracker, workflow engine or lab notebook. cribrate reads
  DVC, MLflow, W&B and notebooks, and `launch` records a run; it does not
  schedule or store experiments.
- Per-assistant plugins beyond generated configuration and MCP.
- A plugin marketplace.
- Preventing a determined process on the signer's own machine from
  tampering.

---

## 12. Open questions

1. **Is the owner's seat representative?** Everything in v0.2a is tuned to
   one person's projects. The first outside user may have different
   errors; we do not know whether trace failures dominate elsewhere.
2. **How much does capture cost?** Is cold-start scan of every report
   enough of a safety net that capture never depends on the assistant's
   diligence, and does the agent's untraced to-do list converge or churn?
3. **Can scan's precision be made high enough?** The result-like filter is
   a guess. If measured precision stays low, the untraced count may need
   to stay agent-only.
4. **Will provenance grades be read?** Grades are more honest than PASS,
   but a busy expert may still read "CONSISTENT, from observed run" as
   "fine". The pilot's validity-class recall is the test.
5. **Who is the demanding reader?** For individuals, nobody yet asks for a
   signed brief; for labs, the PI and director do; for the field, journals
   and funders would have to, which depends on meta-science evidence
   existing first. The design bets on author-side value first.
6. **Does the adversary help or add noise?** Its attacks must be checkable,
   but it may produce many low-value attacks that cost approval time.
   Attack precision is tracked against the noise budget like any question
   class.
7. **Attempts in chat.** Run importers and `launch` catch runs; nothing
   catches analyses done in a chat and never run as code. Agent trace
   digests might bound this; they cannot complete it.
8. **Planting realism.** Planted validity errors made by a model may be
   easier or harder to spot than real ones. The retrospective corpus is
   the check on that.
9. **Spot-rerun cost.** What fraction makes reruns informative without
   dominating a lab's compute depends on a disagreement rate we do not
   have.
10. **Accept without a key.** One-keystroke accept is unauthenticated by
    default. Is that acceptable for internal decisions that feed further
    agent work, or should a lab require confirm-required keys for accept
    too?
11. **Lean niche.** The earlier assessment named AI-assisted Lean work as
    the cleanest niche. If the pilot shows trace is not where the owner's
    time goes, the statement-reading path may be the better focus. Since
    revision 3 it is a roadmap item (v0.3, with definitional-closure
    extraction) that moves forward if that happens; what stays open is
    which signal decides it.
12. **What do platform evidence links contain?** The importers (v0.3)
    assume Kosmos, Science One and the AI Scientist expose links precise
    enough to bind (a file, key and run). If they expose only prose
    pointers, they produce untraced numbers, not claims.

### 12.1 Tracked threats

Reviewed at each minor release, with the date and what changed. Each entry
names the signal to watch and the planned response. Details are in
landscape.md, section 5.

| Threat | Signal | Response |
|---|---|---|
| Google Science One / CoE Audit productised and offered to outside pipelines, bundled with Gemini and co-scientist | A product or API beyond the July 2026 prototype | Import its chains of evidence (v0.3); compete on neutrality across producers and on no model verdicts. |
| Elsevier (Check Integrity plus Clear Skies, acquired Nov 2026) extends publisher screening to computational claims | Product notes naming code, data or numbers against artifacts | Different buyer (editors, not the responsible author); offer the CODECHECK view and in-toto export as inputs. Elsevier is also a possible acquirer. |
| Edison (Kosmos) or Sakana offers its built-in audit to third parties | An audit product or API separate from their own system | Import their links; state that a producer auditing its own output is in an author's position. |
| A frontier lab or GitHub ships claim checks inside its assistant or CI | Release notes for Claude Code, Codex, Gemini CLI or GitHub Actions | Stay the neutral, open format those can call; keep MCP and SKILL.md delivery current. |
| Model-agent auditors (ReAgent, 2609.22111) become the accepted standard | Venue or lab adoption of an LLM-agent audit | The LLM-verifier arm (10.3) is the answer; publish it. Admit their findings as checkable attacks (7.9). |
| 2611.13042 or Study Contracts released as a maintained tool | A tool release or a venue pilot | Cite, interoperate where formats allow, and compare on the public corpus. |
| sciwrite-lint extends from text-against-tables to text-against-artifacts | Release notes | Compete on run binding, decoys and no score; accept its outputs as pointers. |
| K-Veritas or another attestation format becomes the de facto registry | Adoption by a venue or archive | Align the predicate before schema 2 is frozen (6.7). |
| Pangram and detection vendors take the integrity budget at venues | Venue contracts | Not a method rival; position as complementary (claims, not prose authorship). |
| Unverified vendors: Rigor, Reviewer3, Reproduc-io, Lanyon AI, Flare | Primary sources confirming product and method | Verify, then classify in landscape.md; until then, no response. |

---

## Appendix: expert review log

Three independent reviews of revision 1. All three answered "would adopt:
with changes". Below, each must-change item with its disposition and where
it landed. Should-change items that were adopted are noted at the end of
each reviewer's list.

### Reviewer 1: researcher running parallel AI-assisted projects

**Verdict**: would install on day one for scan plus trace over an agent's
report, but not use daily as written because of per-project setup,
claim-level review, untraced numbers routed to the human, author-trusted
exclusions, dead agent sessions, a month-long stopwatch study and a
twelve-item v0.2. **Would adopt**: with changes.

1. **No zero-setup path.** *Accepted.* Cold-start `scan --against` with
   nothing written unless `--save` is v0.2a item 1, the first-60-seconds
   example in 2.1 and the README's first example (1, 2.1, 7.3, 11).
2. **Untraced numbers go to the human.** *Accepted.* Untraced is an agent
   task by default; the human sees only numbers the agent failed to bind
   plus counts; scan flags only result-like numbers by default; scan
   precision is measured and published before the count ships (principle
   11, 7.3, 8.4).
3. **Bindings and exclusions are on the honour system.** *Accepted.*
   Artifact origin and provenance grades (*from observed run* needs a
   digest recorded at run end; "origin unknown, possibly edited" in
   choices); exclusion sensitivity computed with and without; one reason
   per pattern (6.2, 6.3, 6.4).
4. **Seven files and a records directory per repo.** *Accepted.*
   User-level install by default, `--project` opt-in, store outside the
   repository, `sign --commit` and `export` as the only paths into the
   repo, `.git/info/exclude` documented (4.3, 5.6).
5. **"Returned to the agent" assumes a live session.** *Accepted.*
   Session-start instruction and hook, `tasks --prompt`, waiting age with
   stale tasks surfacing as one line (5.5).
6. **Claim is the wrong unit; no cheap verb.** *Accepted.* Inbox grouped by
   project and report; `accept` and `kill` per report; `sign` reserved for
   publish scope; collapsed briefs (8.1, 8.2, 8.6).
7. **50/50 stopwatch study for a month.** *Accepted*, merged with
   reviewer 3's planted errors: 1-in-5 manual-first within-report sample,
   tool-flow time compared with manual-first time and labelled weaker,
   stopping rule kept and tied to sample size (10.2).
8. **Twelve workstreams in v0.2.** *Accepted.* Split into v0.2a and v0.2b;
   `parity` moved into v0.2a; MCP on the official SDK as an extra (4.2,
   11).

Should-change adopted: canaries opt-in for solo use (8.7); wording-based
requirements become agent proposals (6.1); harness drift diff in `parity`
(7.1); statuses cut to four and "claim-lite", drafts and park/drop/promote
removed (8.1, principle 20); estimates labelled until measured (8.1);
short-number refusal replaced by precision warnings to the agent (7.2);
rewritten reports and stable ids (5.4); `conda run`/`pixi run` and emit
helper tested on Windows (4.6); README's first example a real catch (1).

### Reviewer 2: lab and integration engineer

**Verdict**: the shape is right and buildable, but "stable" parts were
not specified tightly enough: digests not reproducible across platforms or
implementations, MCP without project resolution or long-call handling and
running agent commands outside sandboxes, trace without a grammar, and
human-channel heuristics that misfire both ways. **Would adopt**: with
changes.

1. **Digests not reproducible.** *Accepted.* RFC 8785 canonical JSON, NFC,
   NaN/Infinity rejected, measured values as decimal strings; explicit
   UTF-8 and LF for all record I/O; a file-digest rule that never consults
   git. *Partly* on the exact rule: instead of "any valid UTF-8 file is
   normalised", only files with a spec-listed source or prose extension
   are normalised and data files are hashed raw, following reviewer 3's
   CSV point; per-path overrides kept; `doctor` warns about git-tracked
   raw files without `-text`. Vectors ship in v0.2a; the second-language
   verifier in v0.2b, before schema 2 is frozen rather than in v0.4
   (4.5).
2. **MCP project resolution, long calls, Windows stdio.** *Accepted.*
   Explicit `project`, then MCP roots, then an error; jobs with progress
   notifications; binary stdio, stderr logging; negotiated protocol
   version, `structuredContent`, annotations; SDK-client CI on Linux and
   Windows plus a manual smoke matrix (5.2).
3. **Agent-written argv escapes the assistant's sandbox.** *Accepted.*
   Trust-on-first-use `allow` bound to the check-spec digest, `--exec
   none|approved|all` with `approved` default, non-executing checks only
   in v0.2a's MCP (7.7, 5.2).
4. **Trace language unspecified.** *Accepted.* JSON Pointer, table
   selectors, notebook cell ids, a fixed reducer set (adding `std`, which
   reported ± values need), explicit groups, decimal arithmetic with a
   declared rounding mode, case-sensitive sorted globs that refuse
   collisions, vectors (7.2).
5. **Human-channel controls misfire both ways.** *Accepted.* Refusals
   removed; markers and PTY recorded as labelled circumstances; the hook
   documented as a speed bump; a FIDO touch as the one attested channel,
   moved to v0.2b (optional); merged with reviewer 3's
   authenticated/unauthenticated classes (9.2, 5.6).
6. **No compatibility policy; unpinned uvx.** *Accepted.* TOO-NEW instead
   of corrupt; extensions only in `body.ext`; one protocol version for
   envelope, schema and MCP tools; pinned versions in generated configs;
   `agents check` flags mismatch; supported range in `version --json` and
   `serverInfo` (4.2, 4.4).
7. **Claim identity and source of truth undefined.** *Accepted.* ULID at
   capture with slug alias; edits supersede; the record set is
   authoritative; id written back into fenced blocks; no matching by
   statement text (4.4, 5.4).
8. **Storage unsafe for pipelines, HPC and several machines.** *Accepted.*
   `CRIBRATE_STORE`; lock-free content-addressed files with atomic
   replace; ledger as a Merkle root computed at read or anchor time;
   origin stored with `project_id` and collisions refused; git-remote sync
   in v0.2b rather than later (4.3).

Should-change adopted: `ctypes` Job Objects, `shutil.which`, batch-file
quoting and the kept Windows environment set (4.6); per-client install
locations corrected (Codex TOML, Antigravity's own config, Gemini
settings), marker blocks, dry-run default, user and project scope, short
canonical text (5.6); Windows configs naming `uvx.exe` or absolute paths
(4.2, 5.6); `shown` over canonical pre-render text (4.4); DSSE signed over
the PAE with the same key (6.7); `--events jsonl` specified with exit in
the summary event (5.3); `scan_report` and `ingest_report` as MCP tools
(5.2); a committed maintainer for MCP revisions and the low-level SDK
(4.2, 5.2); long paths (4.6); notebook cell ids and the Windows event loop
(4.6, 7.2); large fields in bulk detail (4.4).

### Reviewer 3: meta-science sceptic

**Verdict**: better than v1 and honest in many places, but it overstated
three things: default signatures that the reviewed AI can forge, a trace
"PASS" that confuses consistency with correctness, and an evaluation with
no ground truth that cannot show "without lowering what the signature
means"; AI had no role in validity; "GitHub for research" is overreach.
**Would adopt**: with changes.

1. **Human records forgeable by the reviewed AI.** *Accepted.*
   Authenticated (touch-attested, key with declared confirmation, key) and
   unauthenticated classes; unauthenticated records labelled and their
   channel and timing not shown as facts; `sign` defaults to a key once one
   exists; forged-record test (9.2). *Partly* on timing: FIDO and
   confirm-required keys are v0.2b, so v0.2a ships the labels and the test
   first.
2. **Consistency confused with correctness.** *Accepted.* Provenance
   grades (*matches file*, *from observed run*, *recomputed*) replace the
   three revision-1 labels; PASS renamed CONSISTENT; "numbers not shown to
   come from code" first in "not established" when only *matches file*
   (1, 6.2, 8.1, 8.6).
3. **Evaluation without ground truth.** *Accepted.* Planted errors across
   mechanical and validity classes in a pre-registered fraction of reports,
   key sealed from the owner, a collaborator holding it when possible;
   automatic entry of every report; pre-registered 10-point margin;
   planted-error recall as the headline; the decision rule can stop the
   design but not certify it (10.2). Limits stated: one subject who knows
   planting exists, and a sample too small for formal non-inferiority.
4. **The author agent controls the queue's inputs.** *Accepted.* No author
   input to ranking (`author_importance` advisory); run accounting over the
   observed run set; questions resolved after the agent read them listed
   with diffs; random samples of demoted, suppressed and "not a result"
   items; demotion per author; the brief states that only visible choices
   are listed (6.4, 7.6, 8.3, 8.4, 8.6).
5. **No AI role in validity.** *Partly.* The adversary is adopted with
   checkable attacks only, model family recorded and a statement that
   failed attacks establish nothing; "not established" items are generated
   per claim and ticked one by one at publish scope (7.9, 8.6). It lands
   in v0.2b, not v0.2a, and is opt-in per claim until it has been used
   daily, because its noise cost is unknown (open question 6).
6. **Canaries detectable and leaky.** *Accepted.* Drawn from real past
   errors; injected only at display, never through `list_questions`;
   outcomes logged outside the project; a distinguishability test before
   any attention claim; intervals and "too few to estimate". Combined with
   reviewer 1: opt-in for solo users (8.7).
7. **Scope too large; "GitHub" positioning.** *Partly.* Scope: accepted
   (v0.2a/v0.2b split, MCP on the SDK, Windows digest CI and `study` with
   planted errors in v0.2a, v0.3 conditional on the pilot, standards and
   hosted work behind a named requester). Positioning: the docs lead with
   "CI and review for research claims", as proposed; the owner's
   longer-term goal of a shared layer for research, comparable to hosted
   git for code, is kept as a stated, conditional ambition rather than
   dropped, because it is the owner's goal and costs nothing until a
   requester exists. One deviation: v0.2b (trust and format correctness)
   proceeds in parallel with the pilot instead of waiting for it, because
   it fixes soundness problems rather than adding features (1, 4.1, 11).
8. **Signature overstated; deduplication spreads one answer.** *Accepted.*
   Signature statement split into "shown by the tool" and "asserted by the
   signer"; deduplicated answers show "answered once, in the context of
   claim X" and need per-claim confirmation at publish scope (9.1, 8.4).

Should-change adopted: AI-written tests labelled "strength unmeasured"
(7.6); time on screen removed from the brief and kept only in aggregate
(4.4, 10.1); Clopper-Pearson wording corrected, one-sided vs two-sided
(10.4); cribrate-on-cribrate labelled a demonstration (10.5); kill rule
paired with planted-error recall (10.2); scan false positives counted
against the noise budget from day one (7.3); attempts shown as a lower
bound with trust level in the same line (6.5); data files hashed raw
(4.5); MCP on the official SDK (4.2); model family recorded and
same-family reimplementations not called independent, resolving revision
1's open question 10 (7.8).

### Disagreements between reviewers, and how they were settled

- **Canaries**: reviewer 1 wanted them opt-in; reviewer 3 wanted them made
  indistinguishable. Both adopted: opt-in for solo users, and no attention
  claim from canaries until they pass the distinguishability test.
- **Statuses**: reviewer 1 proposed FAIL, NEEDS YOU, OK, SIGNED; reviewer 3
  proposed renaming PASS to CONSISTENT. Adopted: FAIL, NEEDS YOU,
  CONSISTENT, SIGNED, since "OK" reads as the badge reviewer 3 objected to.
- **Data-file digests**: reviewer 2's "normalise any valid UTF-8 file"
  versus reviewer 3's "hash data raw". Adopted reviewer 3's direction with
  reviewer 2's requirement that the rule depend only on path and bytes.
- **Speed versus authentication**: reviewer 1 wants one-keystroke accept;
  reviewer 3 wants forgery-resistant human records. Adopted both by
  separating accept (unauthenticated, labelled, never an attestation) from
  sign (keyed by default). Whether labs should require keys for accept is
  open question 10.

### Revision 3: landscape survey

Not a review: revision 3 applies section 8 of
[landscape.md](landscape.md) (2026-12-08), plus two papers added to the
survey afterwards (ReAgent, arXiv 2609.22111; Rasheed et al., arXiv
2602.13855). What changed:

- **New section 1a, related work and positioning**: 2611.13042, Study
  Contracts, K-Veritas, Science One/CoE Audit, sciwrite-lint, ReAgent and
  2602.13855, with what each does that cribrate does not and the reverse.
  No novelty is claimed for any single part.
- **Section 1**: 2610.38691 and 2610.11754 cited as outside evidence for
  deterministic checks.
- **Bindings name their run** (`run:`, 6.1, 6.6); `freshness` is per named
  run (7.1); **the decoy rule** makes a value that also appears under
  another run, seed, split or metric key ambiguous (7.2).
- **`lean`** calls Comparator or SafeVerify when installed, with the
  built-in scan as a tested fallback (7.6); **`citation`** adds a
  retraction lookup through Crossref (7.1).
- **Interoperability**: K-Veritas predicate alignment and a
  CODECHECK-compatible view of the brief (6.7).
- **Brief**: a venue-ready AI-involvement section (8.6). SKILL.md shipped
  alongside AGENTS.md (5.6).
- **Evaluation**: an LLM-verifier baseline arm and public corpora (10.3);
  wrong-run numbers and two ReAgent classes added to the planting catalogue
  (10.2); the first outside user is a lab or reproducibility team (10.6).
- **Roadmap**: v0.2a and v0.2b items for the above; v0.3 adds Lean
  statement reading with definitional-closure extraction and importers for
  agent-platform evidence links; a value and sustainability subsection.
- **Open questions**: question 11 updated, question 12 added, and a
  tracked threat list (12.1).

Confirmed without change: `trace` as the headline check, standards as
export formats, no score or badge, delivery to any assistant, local first
and hosted later.
