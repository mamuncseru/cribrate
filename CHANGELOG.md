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
- `scan` reads LaTeX reports (`.tex`, `.ltx`): the document body without
  preamble and comments, sections and the abstract as headings, `tabular`
  rows with their header, captions, `1{,}304` and `\,`/`~` thousands,
  `\pm`, `\%`, `\times 10^{k}`, siunitx `\num{}`, `\SI{}{}` and
  `\qty{}{}`; references, citations, labels, file names, indices, powers
  and the rest of a formula are context. Lines and columns point into the
  `.tex` file. LaTeX version of the demo in `examples/scan-demo`.
- `cribrate scan --exclude GLOB` (repeatable) and `exclude` on the MCP
  `scan_report` tool leave out artifact paths matching a glob relative to
  each `--against` path (case-sensitive, `**` spans folders). Excluded
  files are counted in the summary and under `skipped` in `--json`, which
  now lists every skipped path by reason; a pattern that matches nothing is
  noted.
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
- `cribrate report` has a time section, and `cribrate report --json`
  gives the same record as JSON with a stable `time` object (schema 1):
  per claim and in total, a person's measured seconds (readings
  separately), signing and audit minutes, machine seconds by check type,
  and counts of checks settled by machine, questions that reached a
  person, and questions still open (`docs/time.md`). The brief gives one
  line of the same.
- `cribrate next --minutes N` offers only the questions that fit into N
  minutes, counting the time already spent in the session.
- `values` checks match numbers in `.tex` files as LaTeX writes them:
  `1{,}304`, `1\,304`, `1~304`, `$1{,}304$`, `\num{1304}`, `{.}`, `\%`,
  never inside a longer number and not in comments.
- Results record `PYTHONPATH` as given, and `cribrate lint` warns when it
  holds `.`, a relative entry or an empty one, since check commands
  inherit it.
- Per-check `launcher:` and `env:` on checks that run commands
  (`command`, `rerun`, `values`, `differential`, `lean`), and a project
  `env:` in `cribrate.yml`: a value sets a variable, `null` unsets it
  (`env: {PYTHONPATH: null}`). A check's `launcher:` replaces the
  project's (`[]` for none), so `lake` need not go through a Python
  launcher. The git cribrate runs itself never goes through a launcher.
- `ignore:` in `cribrate.yml`: paths that are never inputs (notes,
  verification logs, documentation). Found in the case study's run 1:
  every `command`, `rerun` and `differential` check, and every `values`
  check with a `run:` entry, depends on all files git sees, because
  cribrate cannot tell what a program reads, so writing
  `verification/*.md` during a run put unrelated results (and their
  mutant questions) out of date. Narrowing that by guessing would be
  unsound; `ignore:` makes it a declared choice, printed on the brief,
  and ignored paths are also left out of scratch copies, so a check that
  does read one fails there. Without `ignore:`, subjects are unchanged.
- Rules may use the math module (`math.log2(x)`, `math.pi`) and, on text
  only, `startswith endswith lower upper strip split replace count find`;
  every other attribute, `_` names, imports and lambdas stay refused.
- Rule self-test: `self_test: {perturb: [{key, by: scale | offset |
  shuffle}]}` for rules that are scale-invariant by construction, and
  `self_test: {reason: ...}`, printed on the brief as "not self-tested:
  reason".
- `git-order` takes `from:`, a heading where the registered text starts.
- `values`: `key:` may be an RFC 6901 JSON Pointer (`/fits/0.1/a`), for
  keys that contain dots; numbers in scientific notation (`2.2e-15`,
  `2.2\times10^{-15}`, `2.2 \cdot 10^{-15}`, `2.2×10⁻¹⁵`, `\num{2.2e-15}`)
  are found in any notation and agree with a value formatted in another
  (`format: "{:.1e}"`).
- `cribrate next --kind KIND` and `cribrate inbox --kind KIND`
  (repeatable: `reading`, `mutant`, `citation`, ...): only those kinds,
  in the order given, shortest first; `inbox --json` gives each
  question's `kind`.
- A check that ends in ERROR writes an ERROR result record with its
  message and seconds. It never counts as passing, replaces no result
  and runs again; its time is in the time report (`machine.errors`,
  `machine.error_seconds`, and `seconds_all_runs`).

### Changed

- `lean` checks require each witness to use the theorems it vouches for:
  the probe follows the constants a witness's proof refers to through the
  project's own modules, and the check fails (`assumptions` not
  established) when a witness reaches none of the listed theorems or a
  listed theorem is reached by no witness. `theorem w : True := trivial`
  no longer passes. Earlier results of `lean` checks with witnesses are
  out of date and run again.

- README rewritten for v0.2: leads with the zero-setup `scan` command,
  install on Windows, macOS and Linux, and use with AI assistants.
- All file I/O is explicit UTF-8; terminal output is forced to UTF-8.
- Version 0.2.0.dev0; the package is marked OS independent.

### Fixed

- A result no longer counts after cribrate's own logic for that check type
  changes in a way that could change its verdict: each check type has a
  behaviour version (`checks.BEHAVIOUR`), and a bumped version puts older
  results OUT OF DATE. `rule`, `values` and `git-order` are at version 2 in
  this release, so their earlier results run again (found when run 1 of the
  CRT-DQI case study kept a COULD NOT FAIL that the new self-test overturns).
- `status` no longer runs COULD NOT FAIL into the check name.
- Windows: a program named in `run:` (and git, which `cribrate status`
  runs) is looked up only on the child's PATH, never in cribrate's own
  working directory, so a `git.bat` or `python.cmd` in a project cannot
  stand in for the real program; PATHEXT now applies to relative paths
  such as `.venv/Scripts/python` on every Python version; `taskkill` is
  taken from the system folder.
- POSIX: Ctrl+C or SIGTERM while a check runs kills the check's whole
  process tree instead of leaving it running.
- New results digest their files by the spec's rule (text files with LF
  line endings), so a Windows checkout with `core.autocrlf` gives the same
  subjects as Linux. Results recorded earlier keep counting while their
  files' bytes are unchanged. The demo marks `.gitignore` `-text`.
- File patterns in claim files are matched case-sensitively on every
  platform; a pattern whose matches differ only in case is refused, and
  `lint` reports such paths and names Windows cannot create (`con`,
  `aux.csv`, `COM¹`, ...).
- Paths in `files:`, `artifacts:` and `produces:` such as `/x`, `D:x` or
  `a\b` are refused on every platform instead of escaping the project on
  Windows.
- git is run with repository-configured programs switched off
  (`core.fsmonitor`, hooks, `core.sshCommand`, pager, credential helper),
  so reading a project's status (CLI or MCP) never runs code named in its
  `.git/config`.
- MCP `scan_report` reads only inside the project: `report` and `against`
  paths that leave it (`..`, `~`, absolute paths, symlinks) are refused.
- MCP `scan_report` reports a report it cannot read (not Markdown, not
  UTF-8) as `E_USAGE`, not as an internal fault.
- MCP on Windows: a path without a drive or share (`/Users/x`, git-bash
  `/c/x`) is refused instead of being read against the server's drive.
- `cribrate mcp` answers every request already sent when the client
  closes stdin (piped or scripted use), instead of dropping them.
- `agents install`: a `cribrate` entry in `~/.claude.json` that cribrate
  did not write (own command, `env`) is refused, as in TOML, instead of
  being replaced.
- `agents install` writes through symlinked config files (dotfiles)
  instead of replacing the link with a regular file.
- `agents install` edits `config.toml` only with a TOML parser to check
  the edit (`tomllib`, or `tomli` on Python 3.10); without one it refuses
  instead of possibly writing invalid TOML.
- `agents install` checks the file again just before replacing it, so a
  write by a running assistant is not lost; the new text is written to a
  private (0600), uniquely named temporary file; a number JSON cannot
  hold (`1e400`) is refused rather than written as `Infinity`.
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

Found by the first real verification run (CRT-DQI case study, run 1):

- Helper files under `cribrate/` (such as `cribrate/tools/x.py` run by a
  `values` or `differential` check) are copied into mutation and `rerun`
  scratch copies, and are inputs of the checks that run code; before,
  they were missing there and the checks ended in ERROR. Only cribrate's
  state (claims, records, signers file) is left out. Subjects change only
  for projects that have such files.
- Results record `PYTHONPATH` as the check's commands get it (after
  `env:` and an `env -u` launcher), not cribrate's own, and `cribrate
  lint` warns only for checks whose commands would get a relative one.
- `git-order` dated a registration from the file's first commit, so a
  registration appended later to an existing file was reported as
  "registered text was edited". The registration is now the first commit
  in which the registered text (to `frozen_until`, from `from:` or the
  file's start) appears in full, ending at the marker or at the end of the
  file; any later change to it, even one undone again, fails, and the
  summary names the commit. A commit that only deletes the file is not an
  edit. Unchanged for files registered in their first commit.
- The rule self-test rescaled only list-of-row data, so a rule over a
  JSON object always came out COULD NOT FAIL. Every group of numbers
  (each key of an object, at any depth, list elements together) is now
  rescaled; tables first, as before.
- docs/checks.md said rules may use `math`; they could not. They can now.
- `values` matches LaTeX numbers inside math spans of Markdown files
  (`$4{,}849{,}845$`), not only in `.tex` files; literal matching
  elsewhere is unchanged.
- A failing `values` check that blocks mutation says what to do (fix the
  text, the errata pattern in docs/checks.md, or `cross: false`); the
  default stays: mutation needs the claim's other checks to pass.
- The mutation summary says how many `values` bindings read a committed
  file and so cannot notice a variant, instead of counting them silently.
- A `values` program that prints text where `format` needs a number is
  an error of that program (a variant noticed, under mutation), not a
  crash of the run.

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
