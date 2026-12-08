# cribrate

*cribrate (verb, rare): to sift.*

**Machines check. A person decides what is left, and signs.**

Research done with AI assistants produces theorems, code, experiments and
literature claims faster than their author can read them. `cribrate` is a
verification engine for that situation. It runs the checks that tools can
decide (a proof kernel, a re-run, a recomputation, a registry lookup, a
second implementation), detects checks that could not have failed, and
hands the researcher only the specific questions that remain, plus one page
to sign. Who answered and who signed is recorded so that a reader can check
it without trusting the author's word.

It does not ask a model whether the work is right. A model may *prepare* a
check (write the test, the Lean witness, the rule's code, the quotation);
a deterministic tool gives the verdict, and the tool is itself tested.

## What it looks like

```console
$ cribrate run
  ASK           prime-count/tests: exited 0; 15 of 19 single-token variants are noticed
                (2 only by the claim's other checks)
  PASS          prime-count/number: 1 quoted value(s) recomputed and equal
  PASS          prime-count/second-implementation: agree on 10 inputs (8 distinct answers)

Next: cribrate next        (2 questions, about 4 min)

$ cribrate
CLAIM                 KIND           STATE  NEEDS MET  QUESTIONS  YOUR TIME
prime-count (public)  computational  ASK    1 of 2     2          7 min

$ cribrate next
prime-count#1   check tests · about 1.5 min · 1 of 2
──────────────────────────────────────────────────────────────────────────

  Nothing that was run tells this line of code/count_primes.py from the
  variants shown. Is the difference harmless for the claim? If it matters,
  add a test that tells them apart.

  code/count_primes.py, line 10

    as written   for i in range(2, int(n**0.5) + 1):
    also passes  for i in range(2, int(n**0.5) + 2):
                                                 ^

  y = harmless   n = matters   u = unsure   o = open the file   s = skip   q = stop  >

$ cribrate brief prime-count      # one page: what machines established, what you
                                  # decided, and what nothing established
$ cribrate sign prime-count
```

`cribrate` with no arguments shows where every claim stands, and every
command ends with the next step.

## The checks

| Check | Establishes | Verdict comes from | Tests itself by |
|---|---|---|---|
| `lean` | derivation; assumptions (with a witness theorem) | Lean's kernel: build, `#print axioms`, and a scan for `sorry`, local axioms, `native_decide`, `implemented_by`, `unsafe`, `opaque` | n/a |
| `command` | execution | Exit status of tests or a script | Running every single-token variant of the code under test; unnoticed variants become questions |
| `rerun` | execution | Regenerating the committed result files in a scratch copy and comparing | n/a |
| `values` | execution | Recomputing each number quoted in the text | Refusing strings too short to be located |
| `rule` | analysis | Executing the pre-registered decision rule on the data | Rescaling each data column: a rule whose verdict never changes is vacuous |
| `git-order` | protocol | Commit ancestry: registration before results, registered text and pinned code unchanged | n/a |
| `differential` | fidelity | Agreement of two independently written implementations on many inputs | Requiring at least five inputs with differing answers |
| `citation` | sources | arXiv or Crossref: the work exists, the title matches, the quotation is in its abstract | Refusing quotations under five words |
| `quote` | sources | Word-for-word match in a local file | Same |
| `reading` | statement, derivation, ... | A named person, reading exactly the listed lines | Bound to the text read |

A claim file cannot declare that a check establishes more than its type
allows. Every skipped need, every narrowing option and every loosened
threshold is printed on the brief.

## What a person still does

- **Answers the questions**: each is one point with the lines at issue,
  and words that fit it (`harmless` or `matters`, `supports` or
  `does not`). The answer that lets a check pass needs a written reason.
  `unsure` sets a question aside; it stays unresolved and is shown as such.
- **Reads what only a person can judge.** For a machine-checked theorem
  that is the statement and its definitions, never the proof. For a written
  proof with no formalization it is the proof: there is no honest shortcut,
  and the tool does not pretend there is one.
- **Signs the brief.** The signature stops applying when the statement, a
  checked file, a check or an answer changes, and says which.
- **Audits a random signed claim in full now and then** (`cribrate audit`).
  The agreement rate is published in the report; until audits exist, the
  report says its own reliability is unmeasured.

## Who signed, and how a reader checks

Results, answers and signatures are immutable, content-addressed records
in the repository. With a `cribrate/signers` file, an answer or signature
counts only if it is signed by a listed SSH key, so nobody can answer or
sign in another person's name; without one, names are typed and labelled
*unsigned name*. A reader runs `cribrate verify`, which executes nothing:
it recomputes every digest, checks every signature and prints the keys it
relied on. [docs/records.md](docs/records.md) gives the format and states
plainly what this does not protect against, including software on the
signer's own machine.

## What is and is not measured

How much of a researcher's time this saves has not been measured, and no
figure is claimed here. The tool records the minutes each answer and
signature took, and the plan for a published evaluation (documented errors
replayed against blind-configured checks, planted errors, and timing) is in
[docs/design/design-v1.md](docs/design/design-v1.md).

## Start

```console
pip install -e .                 # Python 3.10+; depends on PyYAML and cryptography
cd your-project
cribrate init
cribrate identity --name "Your Name"
cribrate new                     # asks for an id and a kind, writes a starter claim file
cribrate lint                    # checks the claim file without running anything
cribrate run
cribrate                         # where things stand, and the next step
```

A runnable example is in [examples/demo](examples/demo).
[docs/method.md](docs/method.md) gives the reasoning and the limits;
[docs/checks.md](docs/checks.md) is the reference for claim files;
[docs/records.md](docs/records.md) covers records, names and signatures.
`cribrate words` explains the vocabulary, and `cribrate agents` prints a
section for `AGENTS.md` or `CLAUDE.md` telling AI assistants what they may
prepare and what they must never do (answer, sign, weaken a check).

Read commands take `--json`. Exit status: 0 fine, 1 a claim fails, 2 wrong
usage or configuration or a check that could not be run, 3 questions
waiting (with `check --strict`).

## Status

Version 0.1.1, the first numbered release. It is built to the design in
[docs/design/design-v1.md](docs/design/design-v1.md), which records what
four independent reviews changed. It has been used on three real claims by
one person on one machine; nothing larger has been tried. The record
format carries a schema number and will be read by later versions; claim
file options may still change before 1.0.

Not built: extraction of a Lean statement's definitional closure,
independent kernel replay, clean-environment reproduction, parallel runs,
hardware-backed signing keys, signed changes to the signers file, Windows.
Model reviewers are deliberately absent; the method page says why.

## License

MIT.
