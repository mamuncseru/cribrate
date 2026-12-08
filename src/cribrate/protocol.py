"""The JSON envelope shared by `--json` output and the MCP server.

Design v2, section 5.3: every machine-readable answer from cribrate has the
same outer shape, so an assistant or a script reads one format whatever the
command::

    {
      "cribrate": "2.0",          # protocol version (not the package version)
      "version": "0.2.0",         # the cribrate package that produced it
      "kind": "scan",             # what `data` holds
      "ok": true,                 # false when anything is in `errors`
      "data": {...},              # the payload; null when there is none
      "errors": [{"code": "E_PROJECT_UNRESOLVED", "message": "..."}],
      "next": "one plain-English line: what to do now"
    }

Error codes are stable strings; their meaning never changes once released.
Exit codes stay as in 5.3 (0 fine, 1 a claim or number fails, 2 usage or a
check that could not run, 3 questions waiting under `--strict`), but some
shells and wrappers mangle exit codes, so readers should prefer `ok` and
`errors`.

This module is deliberately small and has no dependencies beyond the
standard library, so it can be imported on every platform and by every
client (CLI, MCP server, tests).
"""

from __future__ import annotations

import json
from typing import Any

from . import __version__

PROTOCOL = "2.0"

# Stable error codes and what each means, in plain words.  Add, never rename.
CODES = {
    "E_USAGE": "The request was malformed: a missing or wrong argument.",
    "E_PROJECT_UNRESOLVED": "No project was named and none could be worked out.",
    "E_NOT_A_PROJECT": "The folder named as the project is not a cribrate project.",
    "E_NOT_FOUND": "A file, claim or question that was named does not exist.",
    "E_UNKNOWN_TOOL": "No tool or command of that name exists.",
    "E_UNAVAILABLE": "That part of cribrate is not installed or not built yet.",
    "E_CLAIM_SCHEMA": "A claim file does not follow the claim schema.",
    "E_CHECK_ERROR": "A check could not run; this is not a verdict.",
    "E_UNTRUSTED_REPO": "The repository is not trusted to run its checks.",
    "E_NOT_APPROVED": "A person has not approved this exact check specification.",
    "E_TOO_NEW": "A record was written by a newer cribrate than this one.",
    "E_INTERNAL": "cribrate itself failed; please report it.",
}

# Exit codes (5.3).
EXIT_OK, EXIT_FAILS, EXIT_USAGE, EXIT_WAITING = 0, 1, 2, 3


class ProtocolError(Exception):
    """An error with a stable code, turned into an envelope by the caller."""

    def __init__(self, code: str, message: str, next_step: str = ""):
        if code not in CODES:
            raise ValueError(f"unknown error code {code!r}")
        super().__init__(message)
        self.code = code
        self.message = message
        self.next_step = next_step

    def to_dict(self) -> dict:
        """The error as it appears in an envelope's `errors` list."""
        return {"code": self.code, "message": self.message}


def envelope(kind: str, data: Any = None, *, errors: list[dict] | tuple = (), next_step: str = "") -> dict:
    """Build an envelope.  `ok` is derived: true exactly when `errors` is empty.

    `kind` names what `data` holds (`scan`, `status`, `questions`, `error`...).
    `next_step` is one plain-English line telling the reader what to do now.
    """
    errs = [dict(e) for e in errors]
    for e in errs:
        if set(e) - {"code", "message"} or e.get("code") not in CODES or not isinstance(e.get("message"), str):
            raise ValueError(f"malformed error entry {e!r}")
    return {
        "cribrate": PROTOCOL,
        "version": __version__,
        "kind": kind,
        "ok": not errs,
        "data": data,
        "errors": errs,
        "next": next_step,
    }


def error_envelope(err: ProtocolError, kind: str = "error") -> dict:
    """An envelope that carries one error and no data."""
    return envelope(kind, None, errors=[err.to_dict()], next_step=err.next_step)


def dumps(env: dict) -> str:
    """Serialise an envelope.  Same input, same text, on every platform:
    keys keep their insertion order, non-ASCII text is kept as is, and the
    line ending is always LF."""
    return json.dumps(env, indent=1, ensure_ascii=False, default=str) + "\n"


def is_envelope(obj: Any) -> bool:
    """True when `obj` has exactly the envelope's keys with the right types."""
    return (isinstance(obj, dict)
            and list(obj) == ["cribrate", "version", "kind", "ok", "data", "errors", "next"]
            and obj["cribrate"] == PROTOCOL and isinstance(obj["kind"], str) and isinstance(obj["ok"], bool)
            and isinstance(obj["errors"], list) and isinstance(obj["next"], str)
            and obj["ok"] == (not obj["errors"]))


# A JSON Schema of the envelope, used as the MCP tools' output schema.
SCHEMA = {
    "type": "object",
    "properties": {
        "cribrate": {"type": "string", "const": PROTOCOL},
        "version": {"type": "string"},
        "kind": {"type": "string"},
        "ok": {"type": "boolean"},
        "data": {},
        "errors": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"code": {"type": "string"}, "message": {"type": "string"}},
                "required": ["code", "message"],
            },
        },
        "next": {"type": "string"},
    },
    "required": ["cribrate", "version", "kind", "ok", "data", "errors", "next"],
}
