# Contributing to cribrate

Thank you for considering it. cribrate is small, young and run by one
maintainer today (see [GOVERNANCE.md](GOVERNANCE.md)), so every bug
report, test case and real-world report makes a visible difference.

Everyone taking part follows the [code of conduct](CODE_OF_CONDUCT.md).

## Ways to help

- **Use `scan` on a real report and tell us what happened**, with the
  "Report from real use" issue form. Did it save you time? Which flags were
  wrong? These reports feed the evaluation (design-v2, section 10), and a
  report that says "it did not help" is as useful as one that says it did.
- **Report bugs**, especially on Windows and macOS, which have had the
  least use.
- **Pick up an issue labelled `good first issue`** (small, well described,
  no design decisions needed) or `help wanted` (larger, the maintainers
  would welcome help).
- **Improve the documentation.** If something confused you, it will
  confuse the next person.
- **Propose a new check type** with the "New check type" issue form.

## Development setup

You need Python 3.10 or later and git. Lean is needed only for the tests
of the `lean` check, which are skipped if it is not installed.

Linux and macOS:

```console
git clone https://github.com/mamuncseru/cribrate
cd cribrate
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e ".[test]"
python -m pytest -q
```

Windows (PowerShell):

```powershell
git clone https://github.com/mamuncseru/cribrate
cd cribrate
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e ".[test]"
python -m pytest -q
```

With [uv](https://docs.astral.sh/uv/), on any of the three:

```console
uv venv
uv pip install -e ".[test]"
uv run python -m pytest -q
```

On Windows, set `git config core.autocrlf false` in your clone, or
expect line-ending differences in test fixtures until the v0.2a encoding
work lands.

## Tests

- Every behaviour you add needs a test, including edge cases and the
  failure path. A change with no test is unlikely to be merged.
- Run the whole suite before you open a pull request:
  `python -m pytest -q`. CI runs it on several Python versions, and on
  Windows, macOS and Linux once the v0.2a CI work lands.
- Tests must not need the network. Tests that need an optional tool (Lean,
  for example) skip themselves when it is missing.
- Tests must be deterministic: no dependence on time, locale, file system
  order or random seeds that are not fixed.

## Style

- **Python 3.10+.** The only hard dependencies are PyYAML and
  cryptography. Anything else is an optional extra in `pyproject.toml`.
- **Cross-platform.** Windows, Linux and macOS are all first-class. Use
  `pathlib`; open files with `encoding="utf-8"` (and `newline="\n"` when
  writing records); never `shell=True` unless the user asked for a shell;
  no POSIX-only modules (`fcntl`, `os.killpg`, `os.fork`) without a Windows
  branch. Store paths `/`-separated and relative to the project.
- **Deterministic.** The same inputs give the same output on every
  platform. Use `decimal.Decimal` for measured values, never float
  comparison.
- **Plain English** in everything a user reads. Every command's human
  output ends with the next step.
- **Docstrings** on public functions. Keep functions short and names
  descriptive; match the style of the surrounding code.
- Keep pull requests small and focused. One logical change per commit.

## How design decisions are made

Larger changes start as a written proposal, not as code.

- The design lives in [docs/design/](docs/design/).
  [design-v2.md](docs/design/design-v2.md) is the current design, and
  [summary.md](docs/design/summary.md) is the two-page version. Decisions
  are marked **Decision** in place, with the reason.
- To propose a change, open an issue describing the problem, the options
  and what you recommend. If it changes behaviour users rely on, the
  record format or the spec, a pull request against the design document
  follows the discussion.
- Changes to the record format and spec follow the RFC process in
  [GOVERNANCE.md](GOVERNANCE.md).
- Bug fixes and small improvements need only an issue or a pull request.

## Adding a new check type

Today the check types are built into `src/cribrate/checks/`. The planned
route for new types is the plugin model in design-v2, section 7.10 (v0.3):
a check is an executable `cribrate-check-<type>` that reads a JSON request
and writes a JSON result, and the core limits what a plugin's result can
establish. That protocol is not built or frozen yet.

Until then, start with the "New check type" issue form. A good proposal
says:

1. what the check establishes, and what it cannot establish;
2. where its verdict comes from. It must be deterministic: a tool, not a
   model;
3. how the check tests itself, so that a check that cannot fail is
   detected (see "Tests itself by" in the README's table);
4. what question, if any, it leaves for a person.

## Signing off your commits (DCO)

cribrate uses the [Developer Certificate of Origin](https://developercertificate.org/)
instead of a contributor licence agreement. By signing off, you state
that you wrote the change or otherwise have the right to submit it under
the project's licence (MIT). Add the sign-off with `-s`:

```console
git commit -s -m "Explain what the change does"
```

This adds a `Signed-off-by:` line with your name and email as configured
in git. Use a name you are happy to have in the public history. If you
forgot, `git commit --amend -s` fixes the last commit and
`git rebase --signoff main` fixes a branch.

## AI-assisted contributions

You may use AI assistants to write code, tests or documentation. The rules
are the same as for anything else you submit:

- **You are responsible for it.** You have read and understood every line
  and can explain it in review.
- **You have run the tests** on your machine, and they pass.
- **Say so in the pull request** if an assistant wrote a substantial part.
  This is for reviewers' context, not a judgement.
- **No AI-generated verdicts in records.** This is the project's core
  principle, and it applies to contributions too. An assistant may prepare
  a check; it must never answer a question, accept, sign or audit a claim,
  and no code may record a model's output as a verdict or as a person's
  answer. A pull request that lets a model's judgement count as evidence
  will not be merged, however it is framed.

## Pull requests

1. Fork the repository and create a branch from `main`.
2. Make your change, with tests and documentation.
3. Add a line under "Unreleased" in [CHANGELOG.md](CHANGELOG.md).
4. Run `python -m pytest -q`.
5. Open the pull request and fill in the checklist.

A maintainer will try to respond within a week. If nobody has after two,
please leave a comment; it is not a sign that the change is unwelcome.

## Security issues

Do not open a public issue for a security problem. See
[SECURITY.md](SECURITY.md).
