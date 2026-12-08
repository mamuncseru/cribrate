<h1 align="center">cribrate</h1>

<p align="center">
  <b>Machines check. A person decides what is left, and signs.</b><br>
  Verification for research done with AI assistants.
</p>

<p align="center">
  <a href="https://github.com/mamuncseru/cribrate/actions/workflows/tests.yml"><img alt="tests" src="https://github.com/mamuncseru/cribrate/actions/workflows/tests.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue.svg"></a>
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-blue.svg">
  <img alt="Windows | macOS | Linux" src="https://img.shields.io/badge/os-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey.svg">
  <img alt="Status: pre-alpha" src="https://img.shields.io/badge/status-pre--alpha-orange.svg">
</p>

*cribrate (verb, rare): to sift.*

AI assistants write reports, run experiments and draft papers faster than
the person responsible can check them. Most of the errors that person
hunts for are dull: a number that does not match the log, a figure from an
old run, a citation that does not say what the draft says. **cribrate finds
those by machine, so the expert only spends time on what needs an expert.**

It never asks a model whether the work is right. A model may *prepare* a
check (write the test, the proof witness, the second implementation); a
deterministic tool gives the verdict.

## Features

- **Zero-setup number checking.** `cribrate scan` checks every result-like
  number in an agent's report against the run artifacts and says which are
  sourced, ambiguous, stale, nearly right, or have no source at all.
- **Works with any AI assistant.** An MCP server and instruction files for
  Claude Code, Codex, Cursor, Antigravity, Gemini and Copilot. Assistants
  can check and fix their own work; they cannot answer for you or sign.
- **Checks that check themselves.** Tests are mutated to see whether they
  notice; decision rules are perturbed; quotations and second
  implementations must be strong enough to mean something.
- **Only real questions reach you.** One point per question, with the lines
  at issue, and a one-page brief to sign.
- **Signatures a reader can verify offline.** Content-addressed records,
  optional SSH-key signing, and `cribrate verify`, which runs nothing.
- **Cross-platform and open.** Windows, macOS and Linux; MIT licensed; a
  written spec for the record format.

## Quick start

cribrate needs Python 3.10 or later. Its only dependencies are PyYAML and
cryptography. It is not on PyPI yet, so install it from the repository:

```console
pipx install git+https://github.com/mamuncseru/cribrate
# or
uv tool install git+https://github.com/mamuncseru/cribrate
# or, to work on it
git clone https://github.com/mamuncseru/cribrate
cd cribrate
python -m pip install -e ".[test]"
```

The same commands work in Windows PowerShell, macOS and Linux. The test
suite is set up to run on all three in CI, but so far it has only been
run on Linux; please
[report](https://github.com/mamuncseru/cribrate/issues/new/choose)
anything that breaks. For the MCP server, install the extra:
`pip install "cribrate[mcp]"`.


Then check a report. A runnable demo ships with the repository:

```console
$ cd examples/scan-demo
$ cribrate scan mixup-ablation.md --against runs/
```

An excerpt of the real output:

```text
STALE (1)
  15:1  93.1%  Matches only older output: runs/cutmix-s2-old/metrics.json
               /test/acc (x100) has 0.9312; the newer
               runs/cutmix-s2/metrics.json has 0.9240 there.

AMBIGUOUS (1)
  15:52  0.947  2 artifact values round to 0.947: runs/cutmix-s1/metrics.json
                /val/acc; runs/mixup-s2/metrics.json /val/acc. Name the run,
                split or key in the report, or bind the number to its source.

MATCH 9  AMBIGUOUS 1  STALE 1  NEAR 1  NO SOURCE 1  (not checked: 16)
```

The full output is in [examples/scan-demo](examples/scan-demo). `scan`
reads JSON, JSONL, CSV, TSV and notebook outputs, writes nothing, and
exits 1 when any number is flagged, so it also works in CI. Add `--json`
for machine-readable output or hand it to the agent that wrote the report.

A MATCH shows only that the prose agrees with a file, not that the file
came from the right run or method. The claim workflow below covers that gap.

## Using it with AI assistants

An AI assistant may prepare checks and fix what it is told about. It must
never answer questions, sign, or weaken a check.

- `cribrate agents install --for claude,codex` registers the MCP server
  and installs instructions for Claude Code and Codex at user level. It
  prints the diff first and writes only with `--yes`; existing settings
  are merged and backed up, never overwritten.
- `cribrate agents print --for cursor|antigravity|gemini|copilot|generic`
  prints the configuration and instructions to paste into other assistants.
- `cribrate mcp` is the MCP server. Its tools (`scan_report`,
  `get_status`, `list_questions`) only read; there is no tool to answer,
  accept or sign. Every call names its project, or `CRIBRATE_PROJECT` is
  set; it never guesses from the directory it was started in.
- `cribrate agents` still prints a section for `AGENTS.md` or `CLAUDE.md`,
  and `cribrate agents --write AGENTS.md` writes it into the file.

These instructions are advice to a cooperative assistant, not a control.
The controls are the checks themselves and the signed records.

## Checking and signing claims

This workflow exists since v0.1.1. A claim is a short YAML file that
says what is claimed and which checks establish it.

```console
cd your-project
cribrate init
cribrate identity --name "Your Name"
cribrate new          # asks for an id and a kind, writes a starter claim file
cribrate lint         # checks the claim file without running anything
cribrate run          # runs the checks
cribrate              # where every claim stands, and the next step
cribrate next         # the next question for you
cribrate brief CLAIM  # one page: what machines established, what you decided,
                      # and what nothing established
cribrate sign CLAIM
```

A question looks like this:

```text
prime-count#1   check tests · about 1.5 min · 1 of 2

  Nothing that was run tells this line of code/count_primes.py from the
  variants shown. Is the difference harmless for the claim? If it matters,
  add a test that tells them apart.

    as written   for i in range(2, int(n**0.5) + 1):
    also passes  for i in range(2, int(n**0.5) + 2):

  y = harmless   n = matters   u = unsure   o = open the file   s = skip   q = stop  >
```

### The checks

| Check | Establishes | Verdict comes from | Tests itself by |
|---|---|---|---|
| `lean` | derivation; assumptions | Lean's kernel, `#print axioms`, and a scan for `sorry`, local axioms and unsafe constructs | n/a |
| `command` | execution | Exit status of tests or a script | Running single-token variants of the code; variants nothing notices become questions |
| `rerun` | execution | Regenerating committed result files in a scratch copy | n/a |
| `values` | execution | Recomputing each number quoted in the text | Refusing strings too short to locate |
| `rule` | analysis | Running the pre-registered decision rule on the data | Rescaling data columns: a rule whose verdict never changes is vacuous |
| `git-order` | protocol | Commit ancestry: registration before results | n/a |
| `differential` | fidelity | Two independent implementations agreeing on many inputs | Requiring at least five inputs with differing answers |
| `citation` | sources | arXiv or Crossref: the work exists, the title matches, the quotation is in the abstract | Refusing quotations under five words |
| `quote` | sources | Word-for-word match in a local file | Same |
| `reading` | statement, derivation, ... | A named person reading exactly the listed lines | Bound to the text read |

A claim file cannot say that a check establishes more than its type
allows. Every skipped requirement and loosened threshold is printed on the
brief.

### What a person still does

- **Answers the questions.** An answer that lets a check pass needs a
  written reason. `unsure` leaves a question open, and it is shown as open.
- **Reads what only a person can judge.** For a machine-checked theorem
  that is the statement and its definitions, not the proof.
- **Signs the brief.** The signature stops applying when the statement, a
  checked file, a check or an answer changes, and it says which.
- **Audits a random signed claim in full now and then** (`cribrate audit`).

### Who signed, and how a reader checks

Results, answers and signatures are content-addressed records. With a
`cribrate/signers` file, an answer or signature counts only if a listed
SSH key signed it. A reader runs `cribrate verify`, which executes
nothing: it recomputes every digest, checks every signature and prints the
keys it relied on. [docs/records.md](docs/records.md) describes the format
and what it does not protect against.

Read commands take `--json`. Exit status: 0 fine, 1 a claim fails, 2 wrong
usage or a check that could not run, 3 questions waiting (with
`check --strict`). A runnable example is in [examples/demo](examples/demo);
[docs/checks.md](docs/checks.md) is the reference for claim files and
[docs/method.md](docs/method.md) gives the reasoning and the limits.

## Documentation

The documentation site is at **<https://mamuncseru.github.io/cribrate/>**:
installation per OS, a ten-minute walkthrough, one guide per check type,
scan, AI assistants, the CLI reference and a case study. The files below
are also readable here on GitHub.

| Read | For |
|---|---|
| [docs/design/summary.md](docs/design/summary.md) | The idea in two pages |
| [docs/method.md](docs/method.md) | The reasoning and the limits |
| [docs/checks.md](docs/checks.md) | Reference for claim files and checks |
| [docs/records.md](docs/records.md) | Records, names, signatures and the threat model |
| [spec/canonical.md](spec/canonical.md) | The canonical encoding, for other implementations |
| [docs/design/design-v2.md](docs/design/design-v2.md) | The full v2 design and its expert reviews |
| [docs/design/landscape.md](docs/design/landscape.md) | Related work, tools and the value case |
| [ROADMAP.md](ROADMAP.md) · [CHANGELOG.md](CHANGELOG.md) | What is planned and what changed |

## What is and is not measured

How much time cribrate saves has not been measured, and no figure is
claimed. The tool records how long each answer and signature took. The
evaluation plan (planted errors, timing, and a comparison with an LLM
verifier) is in [docs/design/design-v2.md](docs/design/design-v2.md),
section 10.

## Status and roadmap

Pre-1.0, used by its author. Version 0.1.1 has been used on three real
claims by one person on one machine. Version 0.2 is being built to
[docs/design/design-v2.md](docs/design/design-v2.md). The
[two-page summary](docs/design/summary.md) is the short version, and
[ROADMAP.md](ROADMAP.md) is the checklist. The record format carries a
schema number and will be read by later versions; claim file options and
command output may still change before 1.0.

Built in v0.2a so far: scan, the MCP server, assistant install, the
canonical encoding spec and the cross-platform process runner. Not built
yet: capture of claims from agent reports, tasks routed back to agents, and
the inbox across projects (v0.2a, in progress); trace bindings; tested
Windows and macOS support (CI is set up but has not run); hardware-backed
signing keys; sandboxed re-runs; a plugin protocol for new check types
(v0.3). Model reviewers are
left out on purpose; [docs/method.md](docs/method.md) says why.

## Related work

cribrate is close to several 2026 projects, including Study Contracts,
K-Veritas, ReAgent, sciwrite-lint, Google's Science One audit and the
human-in-the-loop framework of arXiv 2611.13042. No single part of
cribrate is new. How it differs, and where those projects are ahead, is in
[docs/design/design-v2.md](docs/design/design-v2.md), section 1a.

## Contributing

Contributions are welcome, from bug reports to new check types. Start
with [CONTRIBUTING.md](CONTRIBUTING.md); issues labelled
`good first issue` are a good way in. If you have used `scan` on a real
report, the "Report from real use" issue form feeds the evaluation
directly, including when the answer is "it did not help". Everyone taking
part follows the [code of conduct](CODE_OF_CONDUCT.md). How decisions are
made is in [GOVERNANCE.md](GOVERNANCE.md), and security reports go through
[SECURITY.md](SECURITY.md).

## Citing

If you use cribrate in research, please cite it using
[CITATION.cff](CITATION.cff). GitHub shows this as "Cite this repository".

## Funding

cribrate is meant to be public infrastructure, maintained by a community
and funded from public or philanthropic sources rather than owned by a
company. No funding has been received yet. What money would pay for, and
how it would be held, is in [docs/funding.md](docs/funding.md).

## License

MIT. See [LICENSE](LICENSE).
