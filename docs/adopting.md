# Adopting it

## An existing project, in an afternoon

1. `warrant init` in the repository root.
2. List the claims. A claim is a sentence you would defend in public: a
   theorem, a number, a table's conclusion, a statement about prior work.
   Most projects have between 5 and 30. Create one file each with
   `warrant new ID --kind KIND`.

    | Kind | Use it for |
    |---|---|
    | `theorem-formal` | A theorem checked by a proof assistant |
    | `theorem-prose` | A theorem with a written proof only |
    | `empirical` | A conclusion drawn from a run under a pre-registered rule |
    | `computational` | A number or table that a program computes |
    | `literature` | A statement about what prior work does or does not contain |
    | `custom` | Anything else; list the obligations yourself |

3. Fill in `artifacts` (the files the claim rests on) and `evidence` (what
   tests, proof checkers and reviewers have already established).
4. Run `warrant status`. Most claims will sit at level 1 or 2. That is the
   honest starting point.
5. Have the sheets prepared for the claims marked `importance: high`. Leave
   the rest until they come up in the queue.
6. Add `warrant check` to CI. With the default policy it fails when a claim
   marked `public: true` is below level 3 or carries a stale sign-off.

## The weekly session

Verification done in fixed blocks keeps pace with research done
continuously; verification done "when there is time" does not.

```console
$ warrant queue --hours 2
```

Take the list from the top. Failed and stale items come first, then the
important ones, shortest first. Sign each as you finish. Stop when the
time is up. Anything the session finds wrong is signed with `--fail` and a
note, which is a result, not a setback.

## Several projects

Each project keeps its own `warrant.yml`. To plan one session across all of
them, run the queue in each and take the union:

```console
for p in ~/projects/*/; do (cd "$p" && [ -f warrant.yml ] && warrant queue --hours 1); done
```

## Working with a model

The division of labour that keeps the person's time small:

| The model | The person |
|---|---|
| Writes the claim files and keeps `evidence` current | Decides what is a claim and how important it is |
| Prepares every sheet, with file and line references | Works through the sheets |
| Runs the independent reviews and the seeding | Reads the findings that were not resolved |
| Verifies each worked example against code before handing it over | Does the worked example by hand |
| Never runs `warrant sign` | Is the only one who does |

The last row is the rule that makes the record mean something.

## What to publish

`warrant report -o VERIFICATION.md` writes a table of every claim with its
level and who discharged what. Publishing it next to a preprint tells
readers which statements a machine checked, which a person checked, and
which are still only cross-examined. That is more than most papers say.
