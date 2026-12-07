"""Check handlers.  Each takes (project, claim, spec) and returns a dict:
status (pass | fail | vacuous | escalated), summary, and optionally details,
escalations and notes (limits of the check, printed on the brief)."""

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
