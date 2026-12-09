"""Check handlers.  Each takes (project, claim, spec) and returns a dict:
status (pass | fail | vacuous | ask), summary, and optionally details,
questions and notes (limits of the check, printed on the brief)."""

from . import cite, deterministic, lean

HANDLERS = {
    "command": deterministic.command,
    "rerun": deterministic.rerun,
    "values": deterministic.values,
    "rule": deterministic.rule,
    "git-order": deterministic.git_order,
    "quote": deterministic.quote,
    "differential": deterministic.differential,
    "reading": deterministic.reading,
    "lean": lean.lean,
    "citation": cite.citation,
}

# How a check type decides, by version.  Bump a type's number whenever a change to
# its code could change a verdict for the same claim and files (a new self-test, a
# different matching rule): results produced by the older logic then go OUT OF DATE
# instead of still counting.  Version 1 adds nothing to subjects, so records made
# before this table existed keep their ids.
BEHAVIOUR = {
    "rule": 2,          # 0.2: self-test rescales JSON objects; math and str methods allowed
    "values": 2,        # 0.2: LaTeX and scientific notation in Markdown math; JSON Pointer keys
    "git-order": 2,     # 0.2: registration is the first commit holding the registered text in full
}
