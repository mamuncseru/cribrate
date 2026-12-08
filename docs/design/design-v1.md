# cribrate 1.0: design

*Status: build steps 1 to 5 of section 6 are in version 0.1.1. What that
version leaves out is listed in section 9.*

*Decisions taken after four independent reviews (architecture, security,
command-line usability, adoption) of [proposal-v1](proposal-v1.md). Where
this page and the proposal differ, this page holds.*

## 1. What the reviews changed

| Proposal | Decision | Why |
|---|---|---|
| Rewrite first | **Fix the soundness bugs in 0.2 first** (section 6) | Eleven defects let a result, a decision or a signature count when it should not |
| Per-claim hash chain | **Dropped.** Records are a content-addressed set with `supersedes` links | A chain forks on every collaboration and does not detect removal; git history is the tamper log |
| In-repo signers file is the authority | **The reader's signer set is the authority.** The in-repo file is a claim to be confirmed out of band | The author controls the repository, so an in-repo list is self-assertion |
| "An assistant cannot sign" | **Narrowed and stated plainly** (section 3.3) | With the user's shell an assistant can alter content, display or tool; only a hardware touch is a real barrier, and it does not prove attention |
| CI-signed results are stronger | **Dropped as a claim.** CI results record where a run happened, nothing more | The author controls the workflow |
| Policy engine, roles, assignment, per-person inbox | **Cut from 1.0.** Use branch protection and review | Convention does this better than code at this scale |
| Parallel DAG scheduler, own sandbox | **Minimum engine only**; refuse untrusted repositories instead of sandboxing them | Checks are independent; a home-grown sandbox is a liability |
| Public plugin API in 1.0 | **Private interface now, frozen after one external check exists** | Freezing early is the costliest promise on the list |
| HTML report, badge, `init --scan` | **Cut.** Markdown report only; any badge shows counts by evidence type | A single "verified" badge overclaims |
| "2-3x less researcher time" | **Removed from the README until measured** | An unmeasured number in a verification tool undermines it |
| Audience: any solo researcher | **First audience: authors of AI-assisted Lean proofs**; experiments second | It is the one case no neighbouring tool covers |

## 2. Data model

### Records

One immutable file per event, content-addressed:

```
cribrate/records/<claim>/<id[:2]>/<id>.json      id = sha256(canonical JSON of the record without its signature)
```

Fields: `schema`, `kind` (`result`, `answer`, `signature`, `audit`,
`signers`), `claim`, `subject` (the digest it is about), `actor`, `at`
(advisory; never used for ordering), `supersedes: [id]`, `body`, `sig`.

- **No ordering.** A result is found by `subject == current digest`.
  Answers are the non-superseded heads per question.
- **Merge is set union.** Disagreeing heads (one says harmless, one says it
  matters) give the state `conflict`, treated as failing until a person
  writes a superseding record. Retraction is the same mechanism.
- **A signature lists the record ids it covers**: exactly the results and
  answers on the brief. Removing one of them breaks the signature.
- Per-mutant detail and other bulk go to the untracked cache, never into
  records. Records are never migrated; readers upcast old versions.

### Two digests

- `subject`: statement, claim kind, canonical check options, input
  manifest, check type and its cache epoch. Results, answers and
  signatures bind to this.
- `env`: toolchain files, lock hash, platform, setup lines. Recorded with
  each result and reported when it differs; it does not void signatures.

### Inputs

`command`, `rerun` and `differential` depend on the whole tracked tree
unless `files:` narrows them; narrowing is printed on the brief. Inputs are
snapshotted before a run and re-verified after it.

## 3. Identity

### 3.1 Mechanism

SSH signatures (`SSHSIG`) in a dedicated namespace `cribrate-record-v1`, so
a touch given for a login or a git push cannot be replayed. The signed
bytes are the stored record payload, verbatim. Verification is done in
pure Python, so a reader needs no particular OpenSSH version; only signing
needs OpenSSH 8.2 or later.

### 3.2 Whose keys count

- `cribrate/signers` lists names, keys and validity dates. A change to it
  is a `signers` record signed by someone already in it.
- `cribrate verify` prints the fingerprints it is trusting and asks the
  reader to confirm them out of band, or takes the reader's own file with
  `--signers`. The reader's set is the one that matters.
- Each record is checked against the signer set in force for that record.
- **Solo mode** (no signers file): answers and signatures carry a typed
  name and are labelled *unsigned name* everywhere. This is what 0.2 does;
  it stays available because many researchers have no suitable key, and it
  is labelled for what it is.

### 3.3 What is and is not protected

Protected with signing keys: nobody can record an answer or signature in
another enrolled person's name; a reader can check offline who signed
which content; removal of a covered record is detectable.

Protected only with a hardware key that requires touch: no signature is
made without a physical act by the key's holder.

Not protected by anything here: an assistant or malware on the signer's
machine changing the content between reading and signing, changing what is
displayed, or changing the tool; a touch given by habit; anything when
software keys or typed names are used; one person enrolling two
identities. The documentation says this in these words. Signatures give
attribution and accountability, not proof of attention.

## 4. Engine (minimum)

- Subprocesses in their own process group, killed as a group on timeout;
  output to files; environment scrubbed to an allowlist (no agent socket,
  no tokens).
- Results written atomically; a lock file per project; `-j` for
  independent checks, default 1.
- Scratch runs copy the files git knows about (tracked and untracked,
  not ignored), with the unmutated baseline run in the scratch first.
- Rule expressions are parsed and restricted to a whitelist of syntax
  nodes; no `eval` of arbitrary code.
- Status `error` (infrastructure failed) is distinct from `fail` (the claim
  failed). An error is never counted as a detection.
- Network checks use HTTPS, store the normalized response in the
  repository, and never cache a transport failure.
- `cribrate verify` on a repository you did not write checks digests and
  signatures only. Re-running someone else's checks is refused unless
  `--trust <commit>` is given; the documentation says to do that in a
  container or CI.

## 5. What the user sees

### Words

| Shown to the user | Internal / old |
|---|---|
| claim, check, brief, sign | unchanged |
| **needs** | obligation |
| **question** (state `ASK`) | escalation (`ESCALATED`) |
| **out of date** | stale |
| **could not have failed** | vacuous |
| **skipped, with reason** | waive |
| **how** | evidence class |
| **example satisfying the hypotheses** | witness |

### Answering

- `cribrate next`: one question per screen, the difference marked, the
  possible answers named for the question (`harmless` / `matters`,
  `supports` / `does not`, `it does` / `it does not`), plus **`unsure`**,
  which parks the question and is shown on the brief as unresolved.
- `cribrate answer <claim>#<n> <answer> -m "reason"` for scripts and
  non-interactive use. Question ids are `claim#n`.
- A wrong answer is retracted by a superseding record.
- Long readings open in the editor at the right line and are resumable.

### Reading the state

- `cribrate` with no arguments: status inside a project, three next steps
  outside one. Every command ends with one `Next:` line.
- `status`: an aligned table, failing first, one line per claim; details
  with `status CLAIM`.
- `brief`: above the fold, the statement, what machines established, what
  you decided, **what nothing established**, and what was narrowed or
  skipped. The check table is below.
- After an edit: what lapsed and why ("signature lapsed: count_primes.py
  changed").
- Wrapped to the terminal, colour only as redundancy, `--plain`, `--json`
  on every read command, documented exit codes (0 fine, 1 a claim fails,
  2 usage or configuration, 3 questions waiting when asked with
  `--strict`).

### Claim files

YAML with a published schema; unknown options are errors; every error
names file, line and fix; `cribrate lint`; `cribrate new` asks four
questions on a terminal. A generated section for assistant instruction
files says how to prepare checks, to run `lint`, never to answer or sign,
never to weaken a check to make it pass, and to report every narrowing
option to the user.

## 6. Build order

1. **Soundness fixes on 0.2**, with tests:
   answers must lapse when the statement, the question or the claim kind
   changes; inputs snapshotted before the run; mutation baseline in the
   scratch and no error counted as a detection; in-place mutation removed;
   toolchain files and history in the digest; unknown options rejected;
   citation cache corrected; process-group timeouts; atomic writes; safe
   rule expressions; scrubbed environment. CI and type checking.
2. **Core**: schema validation, record set, split digests, pure state
   derivation, `--json`; built-in checks on a private interface.
3. **Engine minimum** (section 4).
4. **Signatures, signers, offline `verify`.**
5. **Presentation** (section 5).
6. One external check written against the interface, then freeze it.

Alongside, not after: a real public example of a full record; a PyPI
release; a CI action; a short paper describing the method.

## 7. Evidence before features

The claim that this saves time, or catches errors, is to be tested and
published, with the test registered using the tool itself:

- **Retrospective**: 20 to 40 documented errors (this project's own
  corrected numbers, wrong citations and mis-stated bounds, plus public
  cases), checks configured by someone who does not know the error;
  matched clean controls; report detections and false questions by need.
- **Planted errors at the right grain**: a dropped hypothesis, a degenerate
  example, a rule edited after the fact, a real quotation that does not
  support the attribution, planted by a second person.
- **Time**: minutes logged with and without the tool on matched claims.

What would count against the tool: most real errors fall under needs that
only a reading covers; more than half of code-variant questions are noise;
set-up per claim costs more than the reading it saves; signed claims fail
full audits as often as unsigned ones.

## 8. Not in 1.0

Policy engine and roles; assignment; parallel scheduler beyond `-j`;
sandboxing; public plugin entry points; HTML report; `init --scan`;
Windows; model reviewers; a hosted service.

## 9. What 0.1.1 implements, and what it leaves out

Implemented: the record set with `supersedes`, conflict and retraction;
split subject and environment digests; state computed from records;
schema numbers; lock file, environment capture, errors distinct from
failures; SSH signatures made and verified in Python (so signing does not
need OpenSSH 8.2, contrary to section 3.1), the signers file, solo mode
labelled as unsigned names, offline `verify` with a reader's own signer
list; the vocabulary, `next`, `answer` with `unsure`, `claim#n` ids, the
status table, the brief, `Next:` lines, `--plain`, `--json`, exit codes,
`lint`, the section for assistant instruction files.

Left out, against this design:

- `signers` records: a change to the signers file is an ordinary commit,
  and keys have no validity dates (section 3.2).
- Hardware-backed and agent-held keys cannot sign (section 3.3).
- `-j`, output to files, and an allowlist for the environment: the
  environment is scrubbed by a denylist of credential-like names (section 4).
- `verify --trust <commit>` to re-run another person's checks (section 4).
- Registry responses are cached outside the repository, not stored in it
  (section 4).
- Opening long readings in the editor is offered from `next`, but a
  reading cannot be resumed part-way (section 5).
- Step 6, an external check written against the interface. The interface
  between the core and the checks stays private until then.
- Everything in section 7. No evaluation has been run.
