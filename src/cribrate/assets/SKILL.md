---
name: cribrate
description: Use when you write or revise a research report that contains numbers or claims, or work in a project checked with cribrate. Scan the report for numbers with no source and fix them before handing it in. You prepare checks; you never answer, sign or accept.
---

# cribrate

cribrate checks the numbers and claims in research reports. Machines decide;
a person signs. You prepare the checks and fix what they find.

## Before you hand in a report

1. Run `scan_report` with `project` (absolute path), `report` and `against`
   (the folders holding the results). Without MCP, run
   `cribrate scan REPORT --against RESULTS_DIR --json`.
2. For every number marked NO_SOURCE, STALE, NEAR or AMBIGUOUS: correct the
   value, or make the result file that produced it part of `against`.
3. Run the scan again. Report what you could not fix, with the reason.

## At the start of work

Call `get_status` and `list_questions` with `project`. Fix what a failing
check or a question points at, if it is yours to fix.

## Always

- Write the tests, Lean witnesses, reference implementations and number
  bindings that checks use.
- State every tolerance, narrowed input and exclusion you chose, and why.

## Never

- Answer, accept, reject, kill, sign, allow, audit or waive anything, by any
  route. Those steps are the person's.
- Edit or delete cribrate records, signers files or identity settings.
- Loosen a check, threshold or tolerance to make it pass, or change a check
  after it gave a result without saying why.
- Suggest the answer to a waiting question. Show it as printed.

When something needs a decision, tell the person and stop.
