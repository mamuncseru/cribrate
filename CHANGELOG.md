# Changelog

All notable changes to cribrate are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project
uses [semantic versioning](https://semver.org/spec/v2.0.0.html). Before
1.0, claim file options and command output may change between minor
versions; the record format carries a schema number and older records stay
readable.

## [Unreleased]

Work towards v0.2a; see [ROADMAP.md](ROADMAP.md).

### Added

- `cribrate scan REPORT --against DIR`: checks every result-like number
  in a Markdown report against run artifacts (JSON, JSONL, CSV, TSV,
  notebook outputs) and labels it MATCH, AMBIGUOUS, STALE, NEAR or NO
  SOURCE, with precision warnings where a match is likely by chance. It
  needs no setup and writes nothing. Demo in `examples/scan-demo`.
- `cribrate mcp`: an MCP server (optional extra `cribrate[mcp]`) with
  read-only tools `scan_report`, `get_status` and `list_questions`, and
  explicit project resolution.
- `cribrate agents install` (Claude Code, Codex; dry run by default,
  merge and backup) and `cribrate agents print` for other assistants;
  `AGENTS.md` and `SKILL.md` instructions.
- A JSON envelope shared by `--json` output and the MCP server.
- Canonical encoding specification (`spec/canonical.md`): RFC 8785 JSON,
  the artifact digest rule, and test vectors, with an independent Node
  verifier in `tools/js-verify`. Schema-1 records keep their ids.
- One cross-platform process runner: argv lists, explicit `shell:`,
  `launcher:`, process-tree kill on timeout (Windows Job Objects), and the
  Windows environment variables children need.
- CI on Linux, Windows and macOS, a Node verifier job and a Windows
  `autocrlf` checkout test.
- Design v2 (revision 3) and a survey of related work, tools and market
  (`docs/design/design-v2.md`, `docs/design/landscape.md`).
- A two-page summary of the design for contributors and funders
  (`docs/design/summary.md`).
- Community files: contributing guide with DCO sign-off and a policy for
  AI-assisted contributions, code of conduct (Contributor Covenant 2.1),
  governance, security policy, citation metadata, roadmap, funding page,
  and issue and pull request templates.

### Changed

- README rewritten for v0.2: leads with the zero-setup `scan` command,
  install on Windows, macOS and Linux, and use with AI assistants.
- All file I/O is explicit UTF-8; terminal output is forced to UTF-8.
- Version 0.2.0.dev0; the package is marked OS independent.

### Fixed

- `scan` no longer reports false matches: numbers with a glued unit
  (`12ms`, `45s`) are read whole instead of as a prefix (`1`); bounds such
  as `p < 0.001` are tested as inequalities, and a value that breaks one is
  never a MATCH; differences across runs are formed only between values the
  report itself cites, a crowded or sign-flipped difference is flagged, and
  iteration, step and seed counters are not sources.
- `scan` reads `2.3 \times 10^{-7}` as one number, treats `R^2`, `F_{1}`,
  `t(58)` and the level in `95% CI` as context, and does not make a whole
  report a results section because its title says "Experiment" or
  "Performance".
- `scan` finds STALE for run directories such as `v1-old` next to `v1`.
- `scan` always lists matches that carry a precision warning, with their
  sentence, and `--json` gives each number a `warnings` list; the message
  for groups left out of the difference search gives the right reason.

## [0.1.1] - 2026-12-07

(Not tagged in git yet.)

The first numbered release.

### Added

- Claims in YAML with required needs per kind, and ten check types:
  `lean`, `command` (with single-token mutation of the code under test),
  `rerun`, `values`, `rule` (with rescaling), `git-order`, `differential`,
  `citation`, `quote` and `reading`.
- A question queue for the responsible person (`cribrate`, `inbox`,
  `next`, `answer`), with answer words fitted to each question and a
  written reason required for the answer that lets a check pass.
- One-page briefs and signatures that lapse when the statement, a checked
  file, a check or an answer changes (`brief`, `sign`, `audit`).
- Content-addressed records with a schema number; SSH-signed answers and
  signatures checked against a `cribrate/signers` file; offline
  `cribrate verify`.
- `lint`, `identity`, `words`, `agents`, `report`, `check --strict`, and
  `--json` on read commands.
- Documentation: method, checks reference, records and signatures, and a
  runnable demo.
