"""The record store: one immutable, content-addressed file per event.

    <dir>/<claim>/<id[:2]>/<id>.json      id = sha256(canonical JSON of the record without `sig`)

Records are never edited or deleted; a later record names the ones it
replaces in `supersedes`.  There is no ordering and no clock: the state of
a claim is a function of the *set* of its records, so two people adding
records on different branches merge by taking the union.

The canonical JSON depends on the record's schema (see `canonical`):
schema 1 uses the frozen 0.1 encoding, so every record already written
keeps its id; schema 2 uses RFC 8785 (JCS).  Files are always read and
written as UTF-8 with LF line endings, whatever the platform or locale.
"""

from __future__ import annotations

import codecs
import hashlib
import json
import locale
import os
import secrets
import time
from pathlib import Path

from .canonical import canonical_v1, canonicalize

SCHEMA = 1
KINDS = ("result", "answer", "signature", "audit")
FIELDS = ("schema", "kind", "claim", "subject", "actor", "at", "supersedes", "body")
WINDOWS = os.name == "nt"


def canonical(obj) -> bytes:
    """Deterministic JSON of schema 1: sorted keys, no insignificant space,
    UTF-8.  Frozen; see `canonical.canonical_v1`."""
    return canonical_v1(obj)


def payload(record: dict) -> bytes:
    """The bytes a record's id and signature are computed over: the
    record without `sig`, in the canonical encoding of its schema."""
    body = {k: record[k] for k in FIELDS if k in record}
    schema = record.get("schema", 1)
    if isinstance(schema, int) and not isinstance(schema, bool) and schema >= 2:
        return canonicalize(body)
    return canonical_v1(body)


def record_id(record: dict) -> str:
    return hashlib.sha256(payload(record)).hexdigest()


# ------------------------------ file writing ------------------------------

def replace(src: Path, dst: Path, *, attempts: int = 6, first_delay: float = 0.05) -> None:
    """os.replace, retried briefly on Windows, where a virus scanner or an
    indexer may hold one of the files open for a moment (PermissionError)."""
    for i in range(attempts):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if not WINDOWS or i == attempts - 1:
                raise
            time.sleep(first_delay * (2 ** i))


def write_atomic(path: Path, text: str) -> None:
    """Write `text` to `path` as UTF-8 with LF line endings, through a
    temporary file in the same directory and an atomic replace, so a reader
    never sees half a file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp")
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def read_record_text(path: Path) -> str:
    """A record file as text.  Records are UTF-8.  cribrate 0.1 wrote them
    in the locale's encoding, which on Windows is not UTF-8, so a file that
    is not valid UTF-8 is read once more in that encoding; the content
    digest check that follows decides whether it is genuine."""
    data = Path(path).read_bytes()
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        legacy = locale.getpreferredencoding(False)
        if codecs.lookup(legacy).name in ("utf-8", "ascii"):
            raise
        return data.decode(legacy)


class Store:
    def __init__(self, directory: Path):
        self.dir = Path(directory)
        self._cache: dict[str, list[dict]] = {}

    def add(self, record: dict) -> dict:
        assert record["kind"] in KINDS and record["schema"] == SCHEMA
        rid = record_id(record)
        path = self.dir / record["claim"] / rid[:2] / f"{rid}.json"
        if not path.exists():
            write_atomic(path, json.dumps({k: record[k] for k in (*FIELDS, "sig") if k in record}, indent=1,
                                          sort_keys=True, ensure_ascii=False) + "\n")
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
                    rec = json.loads(read_record_text(path))
                    ok = (isinstance(rec, dict) and record_id(rec) == path.stem and rec.get("claim") == claim
                          and set(rec) <= {*FIELDS, "sig"})         # nothing outside what the name vouches for
                except (json.JSONDecodeError, UnicodeDecodeError, ValueError, TypeError):
                    rec, ok = {}, False
                rec = rec if isinstance(rec, dict) else {}
                out.append(dict(rec, id=path.stem, **({} if ok else {"corrupt": True})))
            self._cache[claim] = out
        return self._cache[claim]

    @staticmethod
    def heads(records: list[dict]) -> list[dict]:
        """Records that no other record in the list supersedes."""
        gone = {s for r in records for s in r.get("supersedes") or []}
        return [r for r in records if r["id"] not in gone]
