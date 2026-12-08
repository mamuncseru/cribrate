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

- Design v2 (revision 3) and a survey of related work, tools and market
  (`docs/design/design-v2.md`, `docs/design/landscape.md`).
- A two-page summary of the design for contributors and funders
  (`docs/design/summary.md`).
- Community files: contributing guide with DCO sign-off and a policy for
  AI-assisted contributions, code of conduct (Contributor Covenant 2.1),
  governance, security policy, citation metadata, roadmap, funding page,
  and issue and pull request templates.

### Changed

- README rewritten for v0.2: leads with the zero-setup `scan` command
  (being built), install on Windows, macOS and Linux, and use with AI
  assistants. Planned features are marked as planned.

### In progress

- `cribrate scan`, the MCP server, `cribrate agents install`, the
  specified canonical encoding, and CI on Windows and macOS. Entries move
  to "Added" as each one lands.

## [0.1.1] - 2026-12-07

(Not tagged in git yet; the release commit is `3ff8489`.)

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
