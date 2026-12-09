# Time recorded

`cribrate report` ends with a time section, and `cribrate report --json`
gives the same numbers under the key `time`. Every number is read from
records; nothing is estimated except `minutes_left`. There is no
counterfactual: the report does not say how long the work would have
taken without cribrate.

Where the numbers come from:

- **A person's seconds** are the `seconds` of answer records. `cribrate
  next` measures them from the moment a question is shown until it is
  answered, so a reading is timed only while its screen is open (open the
  files with `o` and answer before leaving). `cribrate answer` records a
  time only when given `--seconds`; answers without one are counted as
  `answers_untimed`. Every answer that counts is included, also one that a
  later answer replaced: the time was spent.
- **Signing and audit minutes** are what the person stated with `cribrate
  sign --minutes` or `cribrate audit --minutes`. Retracted signatures are
  left out.
- **Machine seconds** are the `seconds` of result records: those the
  claim's current state rests on (`seconds`, `seconds_by_type`), and every
  result ever recorded for the claim, reruns included (`seconds_all_runs`).
  A check that could not be run writes an ERROR record with its seconds;
  those are in `seconds_all_runs` and, separately, in `error_seconds`.

## JSON

`cribrate report --json` prints (and `-o FILE` writes) an object with
`project`, `signers_file`, `claims`, `audits` and `time`. `time` is:

```json
{
 "schema": 1,
 "claims": [
  {
   "id": "decoder",
   "stage": "ready",
   "checks": {"total": 4, "settled_by_machine": 2, "settled_with_a_person": 1,
              "waiting_for_a_person": 1, "not_settled": 0},
   "questions": {"total": 9, "decided": 7, "unsure": 1, "conflict": 0, "open": 1,
                 "reached_a_person": 8},
   "person": {"answer_seconds": 612, "reading_seconds": 480, "question_seconds": 132,
              "answers": 8, "answers_untimed": 0,
              "signing_minutes": 0, "signatures": 0, "signatures_untimed": 0,
              "audit_minutes": 0, "audits": 0, "minutes_left": 5.5},
   "machine": {"seconds": 74.2, "seconds_by_type": {"command": 70.9, "lean": 3.3},
               "results": 4, "seconds_all_runs": 151.0, "runs": 9,
               "error_seconds": 0.0, "errors": 0}
  }
 ],
 "total": {"checks": {...}, "questions": {...}, "person": {...}, "machine": {...}}
}
```

| Key | Meaning |
|---|---|
| `checks.settled_by_machine` | checks that pass and asked no question |
| `checks.settled_with_a_person` | checks that pass after every question they asked was answered |
| `checks.waiting_for_a_person` | checks with a question open or set aside as unsure |
| `checks.not_settled` | checks that fail, could not have failed, could not be run (ERROR), have not run, are out of date or lack a file |
| `questions.decided` | answered yes or no |
| `questions.reached_a_person` | every question with an answer that counts (`total` − `open`) |
| `person.reading_seconds` | the part of `answer_seconds` spent on `reading` checks; the rest is `question_seconds` |
| `person.minutes_left` | cribrate's estimate of the time still owed, as in `cribrate status` |
| `machine.results` | the result records the current state rests on |
| `machine.errors`, `machine.error_seconds` | the ERROR records (a check that could not be run) and their seconds, included in `runs` and `seconds_all_runs` |

`total` has the same keys as a claim, without `id` and `stage`, summed
over the claims. Keys are only added within a `schema`; a change in the
meaning of a key raises `schema`. The output holds no timestamps, so the
same records always give the same JSON.

## Budgets

`cribrate next --minutes N` offers only questions whose estimates fit into
N minutes, in inbox order, and stops when the time actually spent plus the
next estimate would pass N. What is left waits for the next session.

`--kind KIND` (repeatable, on `next` and `inbox`) offers only questions of
those kinds: `reading`, `mutant` (lines whose variants nothing noticed),
`citation`, or another check type. They come in the order the kinds are
given and, within a kind, shortest first, so `cribrate next --kind
citation --kind mutant --minutes 15` spends a quarter of an hour on the
quick items.
