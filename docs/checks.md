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

`env:` sets or unsets variables for the commands: a value sets the
variable, `null` removes it.

```yaml
# cribrate.yml
launcher: [uv, run]               # every command, unless a check says otherwise
env: {PYTHONPATH: null, OMP_NUM_THREADS: "2"}
```

A check that runs commands (`command`, `rerun`, `values`, `differential`,
`lean`) may carry its own `launcher:` and `env:`. The check's `launcher:`
replaces the project's (`launcher: []` or `null` runs the commands
directly, for example `lake` when the project's launcher is meant for
Python); its `env:` is applied over the project's. The git that
cribrate runs itself (for `git-order`, for the list of files, for the
commit recorded with a result) never goes through a launcher and never
gets `env:`.

```yaml
- id: kernel
  type: lean
  dir: formal
  launcher: []                      # lake directly, not through uv
  env: {LEAN_NUM_THREADS: "2"}
```

A timeout stops the command and everything it started. Commands get an
environment without credentials (`*TOKEN*`, `*SECRET*`, `*API_KEY*`, ...)
or agent sockets; on Windows the variables child programs need
(`SYSTEMROOT`, `COMSPEC`, `PATHEXT`, `TEMP`, `TMP`, `USERPROFILE`,
`LOCALAPPDATA`, `APPDATA`) are always kept. Output is read as UTF-8.

`PYTHONPATH` is passed on as it is unless `env:` changes it, and each
result records it as the check's commands got it: after the project's and
the check's `env:`, and after a launcher that is the POSIX `env` program
(`[env, -u, PYTHONPATH, ...]`). A relative entry in it (`.`, `src`, or an
empty entry) makes what a check imports depend on the folder it runs in,
and lets a project module shadow a standard one; `cribrate lint` warns
about it for the checks whose commands would get it.

### What a result depends on, and `ignore:`

A result is about the files the check reads. For most checks those are
the files the check names (`in:`, `json:`, `csv:`, `data:`, `before:`,
`files:` of a reading, ...). A check that runs project code (`command`,
`rerun`, `differential`, and `values` with a `run:` entry) can read any
file, and cribrate cannot tell which, so by default it depends on every
file git sees (tracked, or untracked and not ignored by git), helper files
under `cribrate/` included and cribrate's own state (claims, records,
signers file, `cribrate.yml`) excluded. A new note anywhere in the tree
therefore puts those checks out of date.

Two ways to narrow that, both printed on the brief:

- `files:` on the check: it depends only on the files listed (and on what
  it names itself).
- `ignore:` in `cribrate.yml`: paths that are never inputs, such as
  notes, verification logs and documentation.

```yaml
# cribrate.yml
ignore: [verification/**, docs/**, "*.log"]
```

Ignored paths are left out of what code-running checks depend on and out
of the scratch copies that `rerun` and mutation run in, so a check that
does read an ignored file fails there instead of silently depending on it.
A file a check names itself (`in: [verification/notes.md]`) stays an input
of that check; `cribrate lint` notes such files. Without `ignore:`,
results keep the subjects they had.

The file name must be the claim's `id`. An option the check type does not
know is an error, so a misspelt safeguard cannot be silently off.
`cribrate lint` reads every claim file without running anything and names
the file, the line and the fix.

## Checks

Every check has an `id` and a `type`. A result is reused until the
statement, the check, or a file it reads changes.

A check that cannot be run (a missing program, a crash of cribrate's own
work, a file it cannot parse) ends in ERROR. The run writes an ERROR
record with its message and its seconds, so the machine time is counted
in `cribrate report`; an ERROR never counts as passing, never replaces an
earlier result, and the check runs again at the next `cribrate run`.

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

The variants are tried in a scratch copy of the project: the files git
sees, helper files under `cribrate/` (such as `cribrate/tools/x.py` used by
a `values` or `differential` command) included, cribrate's records and
paths under `ignore:` not.

Before any variant, the command and each of the claim's `values` and
`differential` checks must pass in the clean copy; otherwise a variant
that one of them "notices" could not be told from the failure it already
has, and the check ends in ERROR, saying so. Make the failing check pass
first, or set `cross: false` to vary the code against the command alone
(printed on the brief).

A `values` entry that reads a committed file (`json:`, `csv:`) gives the
same number whatever the code does, so it cannot notice a variant; the
mutation summary says how many such bindings each `values` check has. An
entry with a `run:` that regenerates the number from the code is run again
for every variant, and does notice. Bind the numbers that matter through
the code that computes them if mutation is to use them.

#### Errata: a known error in a text that must not change

A number that is wrong in a pre-registered (frozen) file cannot be
corrected there without breaking `git-order`, and a `values` check bound to
it fails, which also blocks mutation. Do not loosen the binding. Write an
errata file outside the frozen text (`attacks/errata.md`) that states each
printed value, the recomputed one and why they differ; bind the `values`
entries to the errata file (`in: [attacks/errata.md]`); and leave the
frozen number visibly unbound: say so in the claim's statement or in a
`reading` check of the errata file, so that the brief shows it. The check
then passes on what the errata file says, mutation can run, and the
frozen text stays byte-identical.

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
`text` as `format` produces it, not in LaTeX.

Other files (Markdown, the statement) are matched literally, as before,
and in addition inside their math spans (`$...$`, `$$...$$`, `\(...\)`,
`\[...\]`) as in a `.tex` file: `$M = 4{,}849{,}845$` in a Markdown file
is found by `text: "4,849,845"`.

A number in scientific notation is found in any of its notations, in
every file: `2.2e-15`, `2.2E-15`, `2.2\times10^{-15}`, `2.2 \times
10^{-15}`, `2.2\cdot10^{-15}`, `2.2×10⁻¹⁵` and `\num{2.2e-15}` (never
inside a longer number or a longer exponent). The recomputed value and
`text` agree when they have the same mantissa and exponent, so
`format: "{:.1e}"` (which gives `2.2e-15`) can bind `text:
"2.2\\times10^{-15}"`; a mismatch is reported in the form `format` gave
(`the text says 2.2\times10^{-15}, recomputed 1.8e-15`).

`key:` is a dotted path (`window_lemma.ell_1.M`, a number indexing a
list), or, when it starts with `/`, an RFC 6901 JSON Pointer, for keys that
contain dots: `key: /fits/0.1/a` reads `{"fits": {"0.1": {"a": ...}}}`
(`~1` stands for `/` and `~0` for `~` inside a key).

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
abs sorted round float int range zip enumerate set mean stdev sqrt log`,
the math module's functions and constants as `math.NAME` (`math.log2(x)`,
`math.pi`), and, on text only, the methods `startswith endswith lower upper
strip split replace count find` (`r['method'].startswith('lattice')`).
Nothing else can be called or reached: no other attribute, no name that
starts with `_`, no import, no lambda. Rules are project code and are
trusted like any other project code; the limits keep a claim file from
doing more than computing a verdict.

**Self-test.** After the verdict is computed, the numbers in the data are
perturbed one group at a time and the rule is evaluated again. A group is
a column of a table (a CSV file or a JSON list of rows, at any depth) or a
key of a JSON object (`s['rule']['b_rs']`), with the elements of a list
taken together. Each group is multiplied by 0, 0.5, 2, 10 and -1. If no
perturbation changes the verdict, the rule as coded cannot tell outcomes
apart on this data: the check is COULD NOT FAIL.

A rule that is scale-invariant by construction (a ratio of two values of
the same group, such as one column at two sizes) cannot be moved by
rescaling. Declare the perturbation that can move it, or say why none can:

```yaml
  self_test:
    perturb:
      - {key: runs.f_mean, by: shuffle}   # permute the numbers of a column among the rows
      - {key: s.rule.b_crt, by: offset}   # add -10..10 times their largest size
      - {key: /s/fits/0.1/a}              # by: scale (default); a JSON Pointer works too
    # or, or as well:
    reason: "the verdict is a ratio of one column; checked by hand in notes/rule.md"
```

`key` is the data name followed by a path (dots, or a JSON Pointer
starting with `/`); a list on the way stands for each of its elements, and
every number under the key is perturbed together. Declared perturbations
are tried after the default ones. With a `reason`, a rule that no
perturbation moves passes, and the brief says "not self-tested: reason".
`self_test` is printed on the brief as a narrowing.

### git-order

```yaml
- id: registered-first
  type: git-order
  before: notes/registration.md
  after: [data/results.csv]
  frozen_until: "\n---\n"           # text above this marker must not change
  from: "## Follow-up, pre-registered"   # optional: the registered text starts at this heading
  pinned: [code/experiment.py]      # must be unchanged since the registration
```

The registered text is the part of `before` from `from:` (or the file's
start) up to `frozen_until`. The registration is the first commit in which
that text, as it stands now, appears in full, so a registration appended
to an existing file (a follow-up under an earlier one) dates from the
commit that added it, not from the file's first commit; the summary names
that commit. The check fails if the registered text differs in any later
commit (an edit, even one undone later), if a result file was first
committed at or before the registration, or if a `pinned` file changed
since. Without `frozen_until` and `from`, the registration is the file's
first commit, as before.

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

## When a result stops counting

A result is about a *subject*: the claim's kind and statement, the check as
written, every file it depends on, and the version of cribrate's own logic for
that check type. Change any of these and the result is OUT OF DATE until the
check runs again; put the content back and it counts again. The logic version
is bumped only when a change to cribrate could change a verdict for the same
claim and files, and the changelog says so, because it makes earlier results
(and signatures that cover them) lapse.
