# A sample session

What working with an assistant looks like, on the two demos. Your requests
and the assistant's actions are a script of what a session can look like;
**every cribrate output shown is real**, from the transcripts on the other
pages.

## 1. "Check the numbers in the ablation write-up before I read it."

The assistant calls `scan_report` with `report: mixup-ablation.md` and
`against: ["runs"]`, and gets back its to-do list:

```json
--8<-- "_transcripts/mcp-scan.txt"
```

It works through the four flagged numbers. For each, the `data.numbers`
entry gives the line, the sentence and why:

| Number | Status | What a good assistant does |
|---|---|---|
| `0.41` | NO SOURCE | computes the effect size and saves it, or removes the sentence and says so |
| `93.1%` | STALE | uses the newer run's value, or asks you which run is meant |
| `1.83` | NEAR | corrects it from `runs/summary.csv` |
| `0.947` | AMBIGUOUS | names the run in the sentence |

Then it calls `scan_report` again until nothing is flagged, and tells you
what it changed and anything it could not fix.

!!! you "You decide"

    Whether its fixes are right. A clean scan means every number now has a
    source, not that the sources are the right ones.

## 2. "Make the prime count a claim we can sign."

The assistant writes the claim file and its checks (the tests with
`mutate:`, the `values` binding, an independent reference written from
the claim's sentence only), runs `cribrate lint`, then `cribrate run`:

```console
--8<-- "_transcripts/demo-run.txt"
```

It calls `list_questions` and finds two waiting. If a question pointed at
something it could fix (a missing test), it would write the test and run
again. These two are judgements, so it stops and shows them to you **as
printed**:

```console
--8<-- "_transcripts/demo-question.txt"
```

!!! limit "What it must not say"

    Not "this looks harmless", not "I'd answer y". The instructions it was
    given say: *Show it to the person as printed. Do not summarize it and
    do not suggest the answer.*

## 3. You take over

```console
$ cribrate next                 # answer, timed, under your name
$ cribrate brief prime-count    # what machines established, what you decided, what nothing did
$ cribrate sign prime-count
```

The assistant can read the brief afterwards (`cribrate brief` is on its
list); it cannot add to it.
