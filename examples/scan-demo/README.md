# scan demo: check an agent's numbers with no setup

This folder holds an overnight write-up an AI assistant might leave you
(`mixup-ablation.md`) and the run outputs it was written from (`runs/`):
three seeds each of Mixup and CutMix, an older copy of one CutMix run, and a
summary table. The write-up contains a number from the old run, a number that
appears under two different runs, a number that is close but not equal to
what was measured, one number with no source at all, and a derived
"improves by 1.3 points".

`cribrate scan` finds every number in the write-up, sets aside the ones that
are context (years, section and equation numbers, citations, seed counts,
settings such as `lr = 0.1`), and looks each remaining number up among the
numbers in the run outputs. It writes nothing.

## Try it

From this folder, with cribrate installed (`pip install cribrate`, or from
a checkout `pip install -e .`):

```console
$ cribrate scan mixup-ablation.md --against runs/
mixup-ablation.md: 29 numbers, 13 look like results (others: 4 references, 4 settings, 3
counts, 3 dates, 1 citation, 1 year; --all checks them too)
Searched 8 files under runs/ (29 values).

NO SOURCE (1)
  16:51  0.41  No artifact value rounds to 0.41, as written or as a percentage.
               "The mean test loss of Mixup is 1.83, and the effect size is d = 0.41."

STALE (1)
  15:1  93.1%  Matches only older output: runs/cutmix-s2-old/metrics.json /test/acc
               (x100) has 0.9312; the newer runs/cutmix-s2/metrics.json has 0.9240
               there.
               "CutMix seed 2 reached 93.1% on its own."

NEAR (1)
  16:18  1.83  No artifact value rounds to 1.83; nearest is 1.843 at runs/summary.csv
               column=loss_mean&row=method:mixup (0.71% off).
               "The mean test loss of Mixup is 1.83, and the effect size is d = 0.41."

AMBIGUOUS (1)
  15:52  0.947  2 artifact values round to 0.947: runs/cutmix-s1/metrics.json /val/acc;
                runs/mixup-s2/metrics.json /val/acc. Name the run, split or key in the
                report, or bind the number to its source.
                "The best validation accuracy was 0.947."

MATCH (9)
  14:42  1.3  Derived: 0.9422 (runs/summary.csv column=acc_mean&row=method:mixup) -
              0.9290 (runs/summary.csv column=acc_mean&row=method:cutmix) = 0.0132,
              x100; a search candidate only.
              "Mixup improves over CutMix by 1.3 points."
  22:17  0.1  Found at runs/summary.csv column=acc_std&row=method:mixup (x100): 0.0012.
              Precision warning: 20 artifact values lie close to 0.1, so a match is
              likely by chance; give more digits or bind it to its source.
              "| Mixup  | 94.2 ± 0.1    | 3     |"
  22:28  3    2 artifact values round to 3. Precision warning: 31 artifact values lie
              close to 3, so a match is likely by chance; give more digits or bind it to
              its source.
              "| Mixup  | 94.2 ± 0.1    | 3     |"
  23:17  0.6  Found at runs/summary.csv column=acc_std&row=method:cutmix (x100): 0.0062.
              Precision warning: 20 artifact values lie close to 0.6, so a match is
              likely by chance; give more digits or bind it to its source.
              "| CutMix | 92.9 ± 0.6    | 3     |"
  23:28  3    2 artifact values round to 3. Precision warning: 31 artifact values lie
              close to 3, so a match is likely by chance; give more digits or bind it to
              its source.
              "| CutMix | 92.9 ± 0.6    | 3     |"
  ... and 4 more MATCH (--json lists every number)

MATCH 9  AMBIGUOUS 1  STALE 1  NEAR 1  NO SOURCE 1  (not checked: 16)
4 of 9 MATCH carry a precision warning: they may match by chance. These are leads, not
verdicts: a match found by searching shows only that the value exists somewhere in the
artifacts.
Nothing written. Next: fix or source the 4 flagged numbers, or give the list to the
agent that wrote the report: cribrate scan mixup-ablation.md --against runs/ --json
```

The exit status is 1 because four numbers are flagged; it is 0 when every
checked number is MATCH, and 2 for a usage error (a missing file, say).
The output is the same on Windows, macOS and Linux.

## Reading the result

- **NO SOURCE**: no number in `runs/` rounds to 0.41, as written or as a
  percentage, and nothing is within 5%. The effect size was never computed.
- **STALE**: 93.1% is in `runs/cutmix-s2-old/`, but the newer run of the same
  name, `runs/cutmix-s2/`, has 0.9240 at the same key. A directory or file
  whose name says it is older (`-old`, `_bak`, `-prev`, ...) counts as older;
  otherwise the file times decide.
- **NEAR**: 1.83 is within 1% of the mean loss 1.843, but does not round to
  it. A typo, a different run, or a rounding mistake; worth one look.
- **AMBIGUOUS**: 0.947 is the validation accuracy of `mixup-s2` and also of
  `cutmix-s1`. The write-up has to say which run it means (the decoy rule).
- **MATCH**: the value exists in the outputs. This is a lead, not a verdict:
  it shows that the number is somewhere, not that it was computed correctly or
  that it is the right number for the sentence. Short numbers like `0.1` or `3`
  come with a precision warning, because many values round to them by chance;
  a match with a warning is always listed, with its sentence, and its
  `warnings` in `--json` say why (`chance`, `half-even`, `derived`, `bound`).
  "Improves by 1.3 points" was found as a difference of two values in
  `summary.csv` (94.22 - 92.90).

## The same report in LaTeX

`mixup-ablation.tex` is the same write-up as a LaTeX paper. scan reads the
document body: the preamble and `%` comments are left out; sections and the
abstract decide what looks like a result, as Markdown headings do;
`tabular` rows are table rows (the rows above `\midrule` are the header);
`1{,}304`, `\SI{94.2}{\percent}`, `$0.91 \pm 0.02$` and
`2.3\times10^{-7}` are read as numbers; `\ref`, `\cite`, `\label`, file
names, sub- and superscripts and the rest of a formula are context. Lines
and columns point into the `.tex` file, and the number is shown as written.

```console
$ cribrate scan mixup-ablation.tex --against runs/
mixup-ablation.tex: 21 numbers, 13 look like results (others: 4 settings, 3 counts, 1
reference; --all checks them too)
Searched 8 files under runs/ (29 values).

NO SOURCE (1)
  27:6  0.41  No artifact value rounds to 0.41, as written or as a percentage.
              "The mean test loss of Mixup is 1.83, and the effect size is d = 0.41."

STALE (1)
  25:17  93.1\%  Matches only older output: runs/cutmix-s2-old/metrics.json /test/acc
                 (x100) has 0.9312; the newer runs/cutmix-s2/metrics.json has 0.9240
                 there.
                 "CutMix seed 2 reached 93.1% on its own."

NEAR (1)
  26:42  1.83  No artifact value rounds to 1.83; nearest is 1.843 at runs/summary.csv
               column=loss_mean&row=method:mixup (0.71% off).
               "The mean test loss of Mixup is 1.83, and the effect size is d = 0.41."

AMBIGUOUS (1)
  26:2  0.947  2 artifact values round to 0.947: runs/cutmix-s1/metrics.json /val/acc;
               runs/mixup-s2/metrics.json /val/acc. Name the run, split or key in the
               report, or bind the number to its source.
               "The best validation accuracy was 0.947."

MATCH (9)
  24:56  1.3  Derived: 0.9422 (runs/summary.csv column=acc_mean&row=method:mixup) -
              0.9290 (runs/summary.csv column=acc_mean&row=method:cutmix) = 0.0132,
              x100; a search candidate only.
              "Mixup improves over CutMix by 1.3 points."
  35:20  0.1  Found at runs/summary.csv column=acc_std&row=method:mixup (x100): 0.0012.
              Precision warning: 20 artifact values lie close to 0.1, so a match is
              likely by chance; give more digits or bind it to its source.
              "Mixup | 94.2 ± 0.1 | 3"
  35:27  3    2 artifact values round to 3. Precision warning: 31 artifact values lie
              close to 3, so a match is likely by chance; give more digits or bind it to
              its source.
              "Mixup | 94.2 ± 0.1 | 3"
  36:20  0.6  Found at runs/summary.csv column=acc_std&row=method:cutmix (x100): 0.0062.
              Precision warning: 20 artifact values lie close to 0.6, so a match is
              likely by chance; give more digits or bind it to its source.
              "CutMix | 92.9 ± 0.6 | 3"
  36:27  3    2 artifact values round to 3. Precision warning: 31 artifact values lie
              close to 3, so a match is likely by chance; give more digits or bind it to
              its source.
              "CutMix | 92.9 ± 0.6 | 3"
  ... and 4 more MATCH (--json lists every number)

MATCH 9  AMBIGUOUS 1  STALE 1  NEAR 1  NO SOURCE 1  (not checked: 8)
4 of 9 MATCH carry a precision warning: they may match by chance. These are leads, not
verdicts: a match found by searching shows only that the value exists somewhere in the
artifacts.
Nothing written. Next: fix or source the 4 flagged numbers, or give the list to the
agent that wrote the report: cribrate scan mixup-ablation.tex --against runs/ --json
```

The statuses are the ones of the Markdown report: the tokens are read the
same way once the LaTeX is turned into text.

## Leaving files out

`--exclude GLOB` leaves out artifact paths that match the glob, relative to
each `--against` path (`/`-separated and case-sensitive on every platform;
`*` stays within one folder, `**` spans folders). Repeat it for several
patterns. Excluded files are counted in the summary line, never dropped
silently:

```console
$ cribrate scan mixup-ablation.md --against runs/ --exclude cutmix-s2-old
...
Searched 7 files under runs/ (26 values). Skipped 1 path: 1 excluded by --exclude.
```

Use it for large files that are not results (a library's tuning tables, a
vendored dataset) and that would otherwise make chance matches.

## For an assistant

`--json` prints the same result as one JSON object for an agent to work
through: `report`, `against`, `counts`, `skipped` (artifact paths not read,
by reason), and `numbers`, each with its line,
column, sentence, status, candidates, a one-line note and warnings. For example:

```json
{
 "report": "mixup-ablation.md",
 "against": [
  "runs/"
 ],
 "counts": {
  "MATCH": 9,
  "AMBIGUOUS": 1,
  "STALE": 1,
  "NEAR": 1,
  "NO_SOURCE": 1,
  "CONTEXT": 16
 },
 "skipped": {
  "total": 0,
  "reasons": {}
 },
 "numbers": [
  "...",
  {
   "text": "93.1%",
   "line": 15,
   "col": 1,
   "context": "CutMix seed 2 reached 93.1% on its own.",
   "status": "STALE",
   "candidates": [
    {
     "file": "runs/cutmix-s2-old/metrics.json",
     "key": "/test/acc",
     "value": "0.9312",
     "scale": 100
    }
   ],
   "near": null,
   "note": "Matches only older output: runs/cutmix-s2-old/metrics.json /test/acc (x100) has 0.9312; the newer runs/cutmix-s2/metrics.json has 0.9240 there.",
   "warnings": []
  },
  "..."
 ]
}
```

The format is described in `src/cribrate/scan.py`; the reading and matching
rules are in the module texts of `literals.py`, `artifacts.py` and `scan.py`.
