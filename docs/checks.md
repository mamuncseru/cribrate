# Claim files and checks

A claim is one YAML file in `cribrate/claims/`.

```yaml
id: main-result
title: One line, as it would appear in a table
kind: empirical            # theorem-formal | theorem-prose | empirical | computational | literature
importance: high           # high | medium | low: orders the questions
public: true               # `cribrate check` requires public claims to be signed
statement: |
  The claim exactly as you would defend it.
artifacts: []              # extra files whose change should make every result lapse
waive: {}                  # {need: reason}: skip a need; printed on the brief
checks: [...]
```

What each kind needs:

| Kind | Needs |
|---|---|
| `theorem-formal` | derivation, statement, assumptions |
| `theorem-prose` | derivation |
| `empirical` | execution, protocol, analysis |
| `computational` | execution, fidelity |
| `literature` | sources |

`cribrate.yml` may define `setup:`, shell lines run before every command
(activate an environment, extend `PATH`, lower priority).

### How commands are run (Linux, macOS and Windows)

`run:` (and `reference:`, `candidate:`, `build:`) can be written two ways.

- **As a list**, which works the same on every platform and is the
  recommended form: `run: [python, -m, pytest, -q, code]`. Nothing is
  interpreted by a shell. The program is found on `PATH` (with `PATHEXT`
  on Windows); a path such as `tools/check.py` is taken from the check's
  folder.
- **As a string**, which is run by a shell. Without `shell:` it is run
  with `bash -c`, after the `setup:` lines, exactly as in cribrate 0.1, so
  existing claim files behave as before. On Windows that needs a `bash`
  on `PATH` (Git Bash; note that `C:\Windows\System32\bash.exe` is WSL).
  Add `shell: bash`, `sh`, `pwsh` or `cmd` to choose another shell.

`setup:` lines are bash lines, so they apply only to strings run by bash
or sh. For lists, and for `pwsh` or `cmd`, put the environment in
`launcher:` in `cribrate.yml`, an argv prefix such as `[uv, run]`,
`[pixi, run]` or `[conda, run, -n, myenv]`. On Windows, prefer
`conda.exe` or the environment's own `python.exe` to a `.bat` launcher:
cribrate refuses to pass arguments that `cmd.exe` would reinterpret to a
batch file.

A timeout stops the command and everything it started. Commands get an
environment without credentials (`*TOKEN*`, `*SECRET*`, `*API_KEY*`, ...)
or agent sockets; on Windows the variables child programs need
(`SYSTEMROOT`, `COMSPEC`, `PATHEXT`, `TEMP`, `TMP`, `USERPROFILE`,
`LOCALAPPDATA`, `APPDATA`) are always kept. Output is read as UTF-8.

`PYTHONPATH` is passed on as it is, and recorded with each result. A
relative entry in it (`.`, `src`, or an empty entry) makes what a check
imports depend on the folder it runs in, and lets a project module shadow
a standard one; `cribrate lint` warns about it.

The file name must be the claim's `id`. An option the check type does not
know is an error, so a misspelt safeguard cannot be silently off.
`cribrate lint` reads every claim file without running anything and names
the file, the line and the fix.

## Checks

Every check has an `id` and a `type`. A result is reused until the
statement, the check, or a file it reads changes.

### lean

```yaml
- id: kernel
  type: lean
  dir: formal                       # the Lean project
  module: Project                   # what the probe imports
  theorems: [Project.main_theorem]  # full names
  witnesses: [Project.hypotheses_hold]        # establishes `assumptions`
  statement_files: [formal/Project/Defs.lean] # scanned for conventions to check when reading
  build: lake build                 # default; `false` skips the build
```

Fails on a failed build, on `sorry`, a local `axiom`, `native_decide`,
`implemented_by`, `unsafe`, `opaque`, a `debug.` option or
`autoImplicit true` anywhere in the project, and on any axiom outside
`allow_axioms` (default `propext`, `Classical.choice`, `Quot.sound`).

A witness is a theorem stating that some concrete object satisfies all the
hypotheses. Choose it inside the regime the paper is about, not at a
degenerate corner.

A witness must use the theorems it vouches for. The probe follows the
constants that each witness's statement and proof refer to, through the
project's own modules (it stops at Mathlib, Batteries, Lean and core), and
the check fails, saying that `assumptions` is not established, when a
witness reaches none of the listed theorems or a listed theorem is reached
by no witness. A witness may have the statement `True` if its proof applies
the theorem to the concrete object (`have := main_theorem ... ; trivial`);
`theorem w : True := trivial` does not count. Results recorded before this
rule existed are out of date for checks with witnesses and run again.

### command

```yaml
- id: tests
  type: command
  run: python -m pytest -q code
  mutate: [code/compute.py]         # or {path: ..., lines: [10, 80]}
```

With `mutate`, each single-token variant of the listed files is run
against the command and against the claim's `values` and `differential`
checks. Variants that nothing notices are grouped by line and put to a
person. Without `mutate`, the brief says the command's strength was not
measured.

### rerun

```yaml
- id: regenerate
  type: rerun
  run: python code/experiment.py
  produces: [data/results.csv]
  tolerance: 1e-9                   # default: exact
```

### values

```yaml
- id: numbers
  type: values
  values:
    - {text: "78,498", run: "python code/compute.py", format: "{:,}"}
    - {text: "0.948", json: data/out.json, key: threshold.k8, format: "{:.3f}", in: [paper/main.tex], near: "threshold"}
    - {text: "96.50", csv: data/scan.csv, where: {m: 100}, column: best, format: "{:.2f}", in: [notes/results.md]}
```

`text` must equal the recomputed value after `format`, and must occur in
the statement, or in every file under `in`.

In a `.tex` file, `text` is found as LaTeX writes the number: with `{,}`,
`\,`, `{\,}`, `~` or `\thinspace` as the thousands separator, `{.}` as the
decimal point, `\%` for `%`, a math minus or `\textminus`, and inside
`$...$` or `\num{...}` (siunitx, with or without separators). So
`text: "1,304"` with `format: "{:,}"` finds `$1{,}304$`, `1\,304` and
`\num{1304}`. In `.tex` files a match inside a longer number does not count
(`1,304` is not found in `21{,}304`), and comments are skipped. Write
`text` as `format` produces it, not in LaTeX. Other files are matched
literally, as before.

### rule

```yaml
- id: verdict
  type: rule
  data: {runs: data/results.csv}
  rules:
    - {name: FAIL, when: "any(r['attack'] >= r['baseline'] for r in runs if r['m'] >= 40)"}
    - {name: DOWNGRADE, when: "max(r['attack'] for r in runs) > 0.9 * max(r['baseline'] for r in runs)"}
  otherwise: SURVIVES
  claimed: SURVIVES                 # the verdict the text reports
```

Expressions are Python over the loaded data with `any all sum min max len
abs sorted round mean stdev math`. They are project code and are trusted
like any other project code.

### git-order

```yaml
- id: registered-first
  type: git-order
  before: notes/registration.md
  after: [data/results.csv]
  frozen_until: "\n---\n"           # text above this marker must not change
  pinned: [code/experiment.py]      # must be unchanged since the registration
```

### differential

```yaml
- id: second-implementation
  type: differential
  reference: python code/reference.py {input}
  candidate: python code/compute.py {input}
  inputs: [0, 1, 2, 10, 100, 1000]
  independent: "written by a second assistant from the paper's paragraph only"
  files: [code/reference.py, code/compute.py]
```

The value of this check is the independence of the reference. Have it
written by someone, or something, that has seen the claim's sentence and
not the candidate's code. The declaration is printed on the brief.

### citation

```yaml
- id: sources
  type: citation
  sources:
    - id: "arXiv:2408.08292"        # or doi:10.xxxx/...
      title: "Optimization by Decoded Quantum Interferometry"
      says: "DQI reduces optimization problems to decoding problems"
      quote: "uses the quantum Fourier transform to reduce optimization problems to decoding problems"
```

Looks the work up, compares titles, and searches the registry's abstract
for the quotation. A found quotation yields a half-minute item (does it
support `says`?); a missing one yields an item asking the person to open
the source.

### quote

```yaml
- id: quoted
  type: quote
  quotes: [{text: "a sentence of at least five words", in: sources/paper.txt}]
```

### reading

```yaml
- id: read-statement
  type: reading
  establishes: statement            # or derivation, fidelity, sources, analysis
  files:
    - {path: formal/Project/Defs.lean}
    - {path: formal/Project/Main.lean, lines: [10, 30]}
  minutes: 40
```

One question. Answering it records that a named person read exactly
that text; the record lapses if the text changes.
