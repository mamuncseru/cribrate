# Roadmap

This is the short public version of
[design-v2, section 11](docs/design/design-v2.md#11-roadmap). The design
gives the reasons and the details; where the two differ, the design
holds. A ticked box means merged and tested, not released. Dates are not
promised.

Want to help with an item? Comment on its issue, or open one if there is
none. See [CONTRIBUTING.md](CONTRIBUTING.md).

## v0.2a: value on day one (in progress)

The goal is something the author uses every day within weeks.

- [x] **Zero-setup `scan`**: check each result-like number in a markdown
      report against run artifacts (JSON, CSV, TSV, emit JSONL; Parquet
      as an extra). Writes nothing. Its precision is measured on our own
      reports before it feeds anything else.
- [ ] **Encoding and digests** with test vectors; explicit UTF-8 I/O;
      commands as argument lists; CI on Linux, Windows and macOS.
- [ ] **Capture**: claims recorded from fenced blocks in reports, and by
      assistants through `record_claim`.
- [ ] **Checks without execution**: `trace` with provenance grades,
      freshness per named run, parity, run accounting.
- [ ] **Inbox** across projects, grouped by project and report, with
      `accept` and `kill`.
- [ ] **Tasks to agents**: what an assistant can fix goes back to it.
- [x] **MCP server** (`cribrate mcp`, optional extra) with `scan_report`
      and the capture and status tools.
- [x] **`cribrate agents install`** for Claude Code and Codex at user
      level; dry run with a diff; pinned versions; AGENTS.md and SKILL.md
      text.
- [ ] **Store** outside the repository.
- [ ] **Honest labels** for records made without a key.
- [ ] **`cribrate study`**: the pilot's sampling and error-planting tool.

The pilot evaluation (design-v2, section 10.2) starts when v0.2a is in
daily use.

## v0.2b: correctness and reach (alongside the pilot)

- [ ] Execution approval (`allow`) and executing checks through MCP
- [ ] Importers for DVC, MLflow and W&B
- [ ] `agents install` for Cursor, Gemini CLI, Antigravity and Copilot
- [ ] LaTeX scan
- [ ] Hardware-backed (FIDO) signing keys
- [ ] The adversary: AI-prepared, checkable attacks on a claim
- [ ] Sync across the author's machines through a git remote
- [x] A verifier in a second language passing the spec's test vectors
- [ ] Retraction lookup in `citation`
- [ ] Record format (schema 2) frozen

## v0.3: research code and question quality (only if the pilot supports it)

- [ ] Seeds, overlap, replication and spot re-runs (local and Slurm)
- [ ] Notebook execution; R and Julia emit helpers
- [ ] **Plugin protocol** for new check types, with built-in checks behind it
- [ ] Lean statement reading with definitional-closure extraction
- [ ] Importers for evidence links from agent platforms

## Only when an outside group asks

Each starts only with a named requester: RO-Crate and in-toto export,
external timestamping, ORCID binding, a CI action that posts the brief, a
minimal gate for pipelines, a shared store, team queues, public
verification pages.

## 1.0

- [ ] A second implementation of the spec
- [ ] One external check plugin
- [ ] One outside group has used cribrate on real work, with published
      results
- [ ] Record format stable for six months

## Not planned

Judging whether a claim is true or important; model reviewers whose
output counts as evidence; a single score or "verified" badge; a sandbox
of our own; an experiment tracker or workflow engine; a plugin
marketplace. Design-v2, section 11, "Non-goals", gives the reasons.
