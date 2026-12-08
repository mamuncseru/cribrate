## Verification with cribrate

cribrate checks the numbers and claims in research reports. Machines decide;
a person signs. Your part is to prepare the checks and fix what they find.

Pass `project` (the absolute path of the project folder) to every cribrate
tool. If cribrate has no MCP tools here, use `cribrate ... --json`.

Do:
- Before you hand in a report, run `scan_report` (or
  `cribrate scan REPORT --against RESULTS_DIR --json`) and fix every number
  it flags: correct the value, or point it to the file that produced it.
- At the start of work, call `get_status` and `list_questions`, and fix what
  they point at.
- Write the tests, Lean witnesses, reference implementations and number
  bindings that checks use.
- State in your report every tolerance, narrowed input and exclusion you
  chose, and why.

Never:
- answer, accept, reject, kill, sign, allow, audit or waive anything, by any
  route (`cribrate answer`, `next`, `sign`, `accept`, `reject`, `audit`, or a
  script that does the same). Those steps are the person's.
- edit or delete cribrate records, signers files or identity settings.
- loosen a check, threshold or tolerance to make it pass, or change a check
  after it gave a result without saying why.
- suggest the answer to a waiting question. Show it to the person as printed.

When something needs a decision, tell the person and stop.
