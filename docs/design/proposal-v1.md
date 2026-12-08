# cribrate 1.0: architecture proposal

*Draft for review. Nothing here is settled. Version 0.2 is the working
prototype this proposes to replace.*

## 1. Where 0.2 stands

0.2 proved the method on three real claims. As software it is a prototype:

| Area | State in 0.2 | Consequence |
|---|---|---|
| Storage | One JSON file of results and one YAML file of decisions per claim, rewritten whole on every change | Two people (or two processes) lose each other's writes; git merges conflict |
| Identity | A signature is a typed name | Anyone, including an AI assistant with a shell, can sign as anyone |
| Schema | Unversioned YAML, validated ad hoc | Any format change breaks existing projects silently |
| Execution | Sequential, in-process, whole-project copy for scratch runs, `shell=True`, `eval` for rules | Slow on large repositories; unsafe on a repository you did not write |
| Provenance | Result stores a digest and a date | No record of tool versions, environment, machine, or who ran it |
| Extensibility | Check types hard-coded in one dictionary | No Coq, Isabelle, R, notebooks without editing the package |
| Output | Plain `print`, unwrapped, no colour, no machine-readable form | Inbox items are hard to read; nothing can build on the tool |
| Quality | 16 tests, no CI, no type checking, Lean check untested | Regressions will not be caught |
| Scale tested | 3 claims, 1 user, 1 machine | Unknown beyond that |

## 2. Who it is for, in order

1. **A solo researcher working with AI assistants** (today's user).
2. **A small group**: co-authors and an advisor who each verify and sign.
3. **Outside readers**: a referee or artifact evaluator who clones a
   repository and wants to re-verify the record without trusting the author.
4. Later: venues or labs that require a verification record with a submission.

Non-goals for 1.0: a hosted service, a web application, judging novelty,
model-based reviewing.

## 3. Proposed architecture

Five layers, each usable without the ones above it.

```
presentation   CLI (human text, --json), Markdown/HTML report
workflow       inbox, assignment, policy (who must sign what), audit sampling
engine         scheduler, cache, sandbox, environment capture
checks         plugins: lean, command, rerun, values, rule, git-order, ...
core           schema, digests, record log, state derivation, signatures (pure, no subprocess)
```

### 3.1 Core: an append-only, signed record log

Replace the rewritten per-claim files by **one immutable file per event**:

```
cribrate/records/<claim>/<utc-timestamp>-<kind>-<short-hash>.json
```

Kinds: `result`, `decision`, `signature`, `audit`, `assignment`. A record is
never edited or deleted; a later record supersedes it. The state of a claim
is a pure function of the claim file plus its records (replay). Two people
adding records never touch the same file, so git merges are conflict-free
and concurrent processes cannot lose writes.

Every record carries: schema version, claim id, the content digest it is
about, the actor, the time, and the hash of the claim's previous record
(a per-claim hash chain, so removal of a record is detectable).

### 3.2 Identity: cryptographic signatures, not names

- Records made by a person (`decision`, `signature`, `audit`) are signed
  with the person's **SSH key** using `ssh-keygen -Y sign`, the mechanism
  git already uses for signed commits. No new key infrastructure.
- `cribrate/signers` (an OpenSSH `allowed_signers` file, in the repository)
  maps each identity to its public keys and a role: `author`, `reviewer`,
  `external`. Adding or changing a signer is an ordinary reviewed change.
- State derivation **verifies** every human record; one that is unsigned,
  signed by an unknown key, or signed by a key that does not belong to the
  named person does not count. This is what stops A from verifying in B's
  name.
- **Against an AI assistant with shell access**: recommend, and let policy
  require, a key the assistant cannot use silently: a hardware-backed key
  (`sk-ssh-ed25519`, needs a touch) or an agent that confirms each use
  (`ssh-add -c`). The tool reports the key type on every signature so a
  reader can see which signatures needed a physical action.
- Machine results are signed by an **executor** identity (a laptop key or a
  CI key). A result produced in CI and signed by the CI key is stronger
  evidence than one produced on the author's machine; the brief says which.
- **Policy** (`cribrate/policy.yml`): per claim kind or importance, how many
  signatures and from which roles (for example: public claims need one
  author and one non-author; the person who prepared the checks may not be
  the only signer).

### 3.3 Schema

- Every file carries `schema: 1`. A JSON Schema per file type; validation
  errors name the file, line and field and say how to fix it.
- `cribrate migrate` upgrades old projects. Compatibility promise: a 1.x
  release reads every 1.x project.

### 3.4 Engine

- **Scheduler**: checks form a graph keyed by content digest; run in
  parallel (`-j`), resumable, with per-check timeouts and a time budget.
- **Scratch runs** use `git worktree` (tracked files only) instead of
  copying the directory tree.
- **Environment capture** in every result: tool versions (Lean toolchain,
  Python, package lock hash), platform, executor identity, wall time.
- **Mutation at scale**: mutants cached by (file digest, mutant); a budget
  in minutes with stratified sampling when the pool is large; the brief
  states coverage.
- **No `eval`**: rules are parsed into a small whitelisted expression
  language (comparisons, arithmetic, `any/all/mean/...` over rows).
- **Trust modes**: in your own project commands run directly. In a
  repository you did not write (`cribrate verify`), nothing executes
  without `--trust` or a sandbox (container or bubblewrap when available);
  signature and digest verification need no execution at all.

### 3.5 Checks as plugins

A check is a class registered through a Python entry point
(`cribrate.checks`). It declares: the obligations it may establish, its
evidence class, a JSON Schema for its options, `inputs(spec)`,
`run(ctx) -> Result`, and which options count as loosening. Built-in checks
move onto this interface. Intended third-party checks: Coq, Isabelle,
Jupyter, R, Julia, DVC, statcheck-style consistency checks.

### 3.6 Workflow

- **Inbox per person**: items can be assigned; `cribrate inbox` shows mine
  first. A reviewer's inbox on someone else's project contains the readings
  and briefs to countersign.
- **Reviewer flow**: `git clone`, `cribrate verify` (checks every signature,
  digest and hash chain offline; optionally re-runs checks), `cribrate
  next`, `cribrate sign`, pull request.
- **Audit sampling** as today, now signed and attributable.

### 3.7 Presentation

- One rendering layer; every command has `--json`.
- **Inbox item layout**, fixed and wrapped to the terminal:

  ```
  ── 2 of 5 ─ crtdqi-main / read-statement ─────────── about 150 min ──
  QUESTION   Does the formal statement, with these definitions, say what
             the claim says?
  WHY ASKED  A proof kernel checks the statement it was given, not whether
             it is the paper's statement.
  LOOK AT    formal/AUDIT-crtdqi_final.md
             formal/Crtdqi/Capstone.lean  lines 148-175
  IF YES     cribrate accept 9ab57c --note "..."
  IF NO      cribrate reject 9ab57c --note "..."
  ```

- `cribrate next`: interactive walk through the inbox, one item per screen,
  y / n / skip / open in editor, records time spent.
- `cribrate status`: an aligned table; colour only as redundancy
  (`NO_COLOR` honoured); symbols with text labels.
- `cribrate doctor` (environment problems), `cribrate explain <check>`,
  shell completion, progress display for long runs.
- Static HTML report and a badge for a README.

### 3.8 Onboarding

- `cribrate init --scan`: detects a Lean project, test suites, data files,
  a bibliography, and proposes claim files.
- A generated `AGENTS.md` section: instructions for AI assistants on how to
  prepare checks and what they must never do (accept, reject, sign).

### 3.9 Quality

Type hints checked in CI; tests for the record log and state derivation
(including property tests: any interleaving of records gives the same
state); golden tests for terminal output; a tiny Lean project without
Mathlib to test the Lean check; CI on Linux and macOS; semantic versioning.

## 4. Phases

| Phase | Content | Why first |
|---|---|---|
| 1 | Core rewrite: schema, record log, state derivation, SSH signatures, policy; migration from 0.2 | Everything else depends on the data model |
| 2 | Presentation: renderer, inbox layout, `next`, `status` table, `--json`, `doctor` | Daily friction |
| 3 | Engine: parallel scheduler, worktree scratch, environment capture, safe rule language, trust modes | Scale and safety |
| 4 | Plugin interface; reviewer flow; CI action; HTML report | Growth |

## 5. Questions for reviewers

1. Is an append-only record log in git the right store, or is it
   over-engineering for a tool with tens of claims per project?
2. Is SSH signing the right identity mechanism? What breaks (key rotation,
   lost keys, people without SSH keys, Windows)?
3. Can anything actually stop an AI assistant with the user's shell from
   signing, or is that claim theatre?
4. What is missing from the threat model?
5. What here will users never use and should be cut?
6. What would make a busy researcher abandon the tool in the first hour?
7. Is the phase order right?
