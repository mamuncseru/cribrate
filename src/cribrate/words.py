"""Text that is printed as it stands: the glossary and the section for
assistant instruction files."""

GLOSSARY = """\
claim        One statement you would defend, in its own file under cribrate/claims/.
needs        What must be established for a claim of its kind: for a formal
             theorem the derivation, the statement and the assumptions; for an
             experiment the execution, the protocol and the analysis.
check        One thing a machine runs to establish a need.
how          The kind of evidence a check gives: proof kernel, recomputed,
             re-executed, independent recomputation, registry lookup, version
             history, text match, read by a person.
question     What a check could not decide and puts to a person. Each has an
             id of the form CLAIM#N.
PASS         The check ran on the present content and found nothing wrong.
FAIL         The check found the claim wrong, or a person answered that a
             point matters.
ASK          The check has questions waiting for a person.
COULD NOT FAIL   The check would have passed whatever the work said, so it
             establishes nothing.
OUT OF DATE  The content changed after the check ran. Run it again.
NOT RUN      No result yet.
MISSING      A file the check names does not exist.
unsure       An answer that sets a question aside. It stays unresolved and is
             shown as such on the brief.
brief        The one page to read before signing: the statement, what
             machines established, what you decided, what nothing established.
sign         A named person states that they read the brief and stand behind
             the claim as it is now. It lapses when the content changes.
skipped      A need the claim file sets aside, with a reason. Printed on the brief.
narrowed     An option in the claim file that makes a check cover less.
             Printed on the brief.
signers      cribrate/signers: the keys whose answers and signatures count.
             Without it, names are typed and labelled "unsigned name".
record       One immutable file per result, answer, signature or audit, under
             cribrate/records/. Records are never edited; a later one replaces
             an earlier one by naming it.
audit        A full manual check of a signed claim drawn at random, to measure
             how often signatures hold up.
"""

BEGIN, END = "<!-- cribrate:begin -->", "<!-- cribrate:end -->"

AGENTS = f"""{BEGIN}
## Verification with cribrate

This project records what has been verified with `cribrate`. Claims are in
`cribrate/claims/*.yml`; `cribrate words` explains the vocabulary.

You may:
- write or extend checks in a claim file, and the tests, Lean witnesses,
  rule expressions and quotations they use;
- run `cribrate lint`, `cribrate run`, `cribrate status`, `cribrate inbox`,
  `cribrate brief CLAIM` and `cribrate verify`;
- fix the work when a check fails.

You must never:
- run `cribrate answer`, `cribrate next`, `cribrate sign` or
  `cribrate audit --agree/--disagree`, or write files under
  `cribrate/records/` by any other means. Those record a person's judgement;
- change a check, its options or a test so that a failing check passes. If a
  check is wrong, say so and let the person decide;
- edit `cribrate/signers` or anyone's key or identity settings.

Always:
- run `cribrate lint` after editing a claim file;
- tell the person about every option that narrows a check (`files`, `lines`,
  `max`, `tolerance`, `allow_axioms`, `cross: false`, `waive`, ...) when you
  add or change one, with the reason;
- when a question is waiting, show it to the person as printed. Do not
  summarize it and do not suggest the answer.
{END}
"""
