"""The record store: one immutable, content-addressed file per event.

    <dir>/<claim>/<id[:2]>/<id>.json      id = sha256(canonical JSON of the record without `sig`)

Records are never edited or deleted; a later record names the ones it
replaces in `supersedes`.  There is no ordering and no clock: the state of
a claim is a function of the *set* of its records, so two people adding
records on different branches merge by taking the union.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

SCHEMA = 1
KINDS = ("result", "answer", "signature", "audit")
FIELDS = ("schema", "kind", "claim", "subject", "actor", "at", "supersedes", "body")


def canonical(obj) -> bytes:
    """Deterministic JSON: sorted keys, no insignificant space, UTF-8.
    Records hold strings, integers, booleans, lists and objects only."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def payload(record: dict) -> bytes:
    """The bytes a record's id and signature are computed over."""
    return canonical({k: record[k] for k in FIELDS if k in record})


def record_id(record: dict) -> str:
    return hashlib.sha256(payload(record)).hexdigest()


class Store:
    def __init__(self, directory: Path):
        self.dir = Path(directory)
        self._cache: dict[str, list[dict]] = {}

    def add(self, record: dict) -> dict:
        assert record["kind"] in KINDS and record["schema"] == SCHEMA
        rid = record_id(record)
        path = self.dir / record["claim"] / rid[:2] / f"{rid}.json"
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(f".{rid}.{os.getpid()}.tmp")
            tmp.write_text(json.dumps({k: record[k] for k in (*FIELDS, "sig") if k in record}, indent=1, sort_keys=True,
                                      ensure_ascii=False) + "\n")
            os.replace(tmp, path)
        self._cache.pop(record["claim"], None)
        return dict(record, id=rid)

    def all(self, claim: str) -> list[dict]:
        """Every record of the claim.  A file whose content does not hash to
        its name has been altered; it is returned with `corrupt: True` and
        counts for nothing."""
        if claim not in self._cache:
            out = []
            for path in sorted((self.dir / claim).glob("*/*.json")):
                try:
                    rec = json.loads(path.read_text())
                    ok = (isinstance(rec, dict) and record_id(rec) == path.stem and rec.get("claim") == claim
                          and set(rec) <= {*FIELDS, "sig"})         # nothing outside what the name vouches for
                except (json.JSONDecodeError, UnicodeDecodeError):
                    rec, ok = {}, False
                out.append(dict(rec, id=path.stem, **({} if ok else {"corrupt": True})))
            self._cache[claim] = out
        return self._cache[claim]

    @staticmethod
    def heads(records: list[dict]) -> list[dict]:
        """Records that no other record in the list supersedes."""
        gone = {s for r in records for s in r.get("supersedes") or []}
        return [r for r in records if r["id"] not in gone]
