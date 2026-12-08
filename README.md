# cribrate

*cribrate (verb, rare): to sift.*

**Machines check. A person decides what is left, and signs.**

Research done with AI assistants produces theorems, code, experiments and
literature claims faster than their author can read them. `cribrate` is a
verification engine for that situation. It runs the checks that tools can
decide (a proof kernel, a re-run, a recomputation, a registry lookup, a
second implementation), detects checks that could not have failed, and
hands the researcher only the specific questions that remain, plus one page
to sign.

It does not ask a model whether the work is right. A model may *prepare* a
check (write the test, the Lean witness, the rule's code, the quotation);
a deterministic tool gives the verdict, and the tool is itself tested.

## What it looks like

```console
$ cribrate run
  ESCALATED prime-count/tests: exited 0; 16 of 19 single-token variants are noticed (2 only by the claim's other checks)
  PASS      prime-count/number: 1 quoted value(s) recomputed and equal
  PASS      prime-count/second-implementation: agree on 10 inputs (8 distinct answers)

1 item(s) in the inbox.

$ cribrate inbox
[4e9565ca16] prime-count / tests  (about 2.5 min)
    code/count_primes.py, line 17: nothing that was run tells the line as written from these 3 variants. ...
      as written:  print(count_primes(int(sys.argv[1]) if len(sys.argv) > 1 else 10**6))
      also passes: print(count_primes(int(sys.argv[1]) if len(sys.argv) >= 1 else 10**6))
      ...

$ cribrate accept 4e95 --note "default argument only; the claim's number is computed with the argument given"
$ cribrate brief prime-count      # one page: what established what, and what nothing established
$ cribrate sign prime-count
```

## The checks

| Check | Establishes | Verdict comes from | Tests itself by |
|---|---|---|---|
| `lean` | derivation; assumptions (with a witness theorem) | Lean's kernel: build, `#print axioms`, and a scan for `sorry`, local axioms, `native_decide`, `implemented_by`, `unsafe`, `opaque` | n/a |
| `command` | execution | Exit status of tests or a script | Running every single-token variant of the code under test; unnoticed variants go to a person |
| `rerun` | execution | Regenerating the committed result files in a scratch copy and comparing | n/a |
| `values` | execution | Recomputing each number quoted in the text | Refusing strings too short to be located |
| `rule` | analysis | Executing the pre-registered decision rule on the data | Rescaling each data column: a rule whose verdict never changes is vacuous |
| `git-order` | protocol | Commit ancestry: registration before results, registered text and pinned code unchanged | n/a |
| `differential` | fidelity | Agreement of two independently written implementations on many inputs | Requiring at least five inputs with differing answers |
| `citation` | sources | arXiv or Crossref: the work exists, the title matches, the quotation is in its abstract | Refusing quotations under five words |
| `quote` | sources | Word-for-word match in a local file | Same |
| `reading` | statement, derivation, ... | A named person, reading exactly the listed lines | Bound to the text read |

A claim file cannot declare that a check establishes more than its type
allows. Every waiver, every narrowing option and every loosened threshold
is printed on the brief.

## What a person still does

- **Decides the inbox**: each item is one question with the lines at issue.
  Accepting requires a written reason. Rejecting fails the claim.
- **Reads what only a person can judge.** For a machine-checked theorem
  that is the statement and its definitions, never the proof. For a written
  proof with no formalization it is the proof: there is no honest shortcut,
  and the tool does not pretend there is one.
- **Signs the brief.** The signature lapses when the statement, a checked
  file, a check or a decision changes.
- **Audits a random signed claim in full now and then** (`cribrate audit`).
  The agreement rate is published in the report; until audits exist, the
  report says its own reliability is unmeasured.

## What is and is not measured

How much of a researcher's time this saves has not been measured, and no
figure is claimed here. The tool records the minutes each answer and
signature took, and the plan for a published evaluation (documented errors
replayed against blind-configured checks, planted errors, and timing) is in
[docs/design/design-v1.md](docs/design/design-v1.md).

## Start

```console
pip install -e .                 # Python 3.10+, depends only on PyYAML
cd your-project
cribrate init
cribrate new main-result --kind empirical     # or theorem-formal, theorem-prose, computational, literature
cribrate run
cribrate inbox
```

A runnable example is in [examples/demo](examples/demo).
[docs/method.md](docs/method.md) gives the reasoning and the limits;
[docs/checks.md](docs/checks.md) is the reference for claim files.

## Status

Version 0.2, a working prototype. The design for 1.0, and what four independent
reviews changed in it, is in [docs/design/design-v1.md](docs/design/design-v1.md).
File formats will change before 1.0. Not yet built: extraction
of a Lean statement's definitional closure, independent kernel replay,
clean-environment reproduction, model reviewers. See the method page for
why model reviewers are deliberately absent from this version.

## License

MIT.
