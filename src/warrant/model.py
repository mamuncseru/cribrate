"""Claims, obligations, evidence, sign-offs and the assurance level.

A project is a directory holding ``warrant.yml``.  Each claim is one YAML
file.  A claim carries a list of *obligations*: the separate questions that
must be answered before the claim can be trusted.  An obligation is
discharged either by a machine (recorded as evidence) or by a named person
(recorded as a sign-off bound to a digest of what was looked at).  The
assurance level is computed from these records and is never typed in.
"""

from __future__ import annotations

import glob
import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

CONFIG = "warrant.yml"
IMPORTANCE = {"high": 3, "medium": 2, "low": 1}
LEVEL_NAMES = {
    0: "asserted",
    1: "machine-supported",
    2: "cross-examined",
    3: "attested",
    4: "independently attested",
}

# kind -> [(obligation, who discharges it by default, default minutes for a person)]
PROFILES = {
    "theorem-formal": [
        ("derivation", "machine", 0),
        ("fidelity", "human", 120),
        ("assumptions", "human", 30),
        ("scope", "human", 20),
    ],
    "theorem-prose": [
        ("derivation", "human", 180),
        ("assumptions", "human", 30),
        ("scope", "human", 20),
    ],
    "empirical": [
        ("execution", "machine", 0),
        ("protocol", "machine", 0),
        ("analysis", "human", 30),
        ("scope", "human", 15),
    ],
    "computational": [
        ("execution", "machine", 0),
        ("fidelity", "human", 30),
        ("scope", "human", 10),
    ],
    "literature": [
        ("sources", "human", 30),
        ("scope", "human", 15),
    ],
    "custom": [],
}

_CHECKBOX = re.compile(r"^\s*[-*] \[[ xX]\]", re.M)


class WarrantError(Exception):
    pass


@dataclass
class Obligation:
    name: str
    who: str                      # "machine" or "human"
    minutes: int = 0
    sheet: str | None = None      # the page a person works through
    items: int | None = None      # number of checkable items, for sampling


@dataclass
class Claim:
    id: str
    title: str
    kind: str
    statement: str
    importance: str = "medium"
    public: bool = False
    artifacts: list[str] = field(default_factory=list)
    evidence: list[dict] = field(default_factory=list)
    obligations: dict[str, Obligation] = field(default_factory=dict)
    path: Path | None = None


@dataclass
class State:
    obligation: Obligation
    state: str                    # discharged | open | stale | failed | missing
    by: str = ""                  # who or what discharged it
    detail: str = ""


def find_root(start: Path | None = None) -> Path:
    here = (start or Path.cwd()).resolve()
    for d in [here, *here.parents]:
        if (d / CONFIG).exists():
            return d
    raise WarrantError(f"no {CONFIG} found here or above; run `warrant init`")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Project:
    def __init__(self, root: Path | None = None):
        self.root = find_root(root)
        self.config = yaml.safe_load((self.root / CONFIG).read_text()) or {}
        self.claims_dir = self.root / self.config.get("claims", "warrant/claims")
        self.signoffs_dir = self.root / self.config.get("signoffs", "warrant/signoffs")
        self.claims = {c.id: c for c in map(self._load, sorted(self.claims_dir.glob("*.yml")))}

    # ------------------------------ loading ------------------------------

    def _load(self, path: Path) -> Claim:
        d = yaml.safe_load(path.read_text()) or {}
        for key in ("id", "title", "kind", "statement"):
            if not d.get(key):
                raise WarrantError(f"{path.name}: missing `{key}`")
        kind = d["kind"]
        if kind not in PROFILES:
            raise WarrantError(f"{path.name}: unknown kind `{kind}` (use one of {', '.join(PROFILES)})")
        if d.get("importance", "medium") not in IMPORTANCE:
            raise WarrantError(f"{path.name}: importance must be high, medium or low")
        obs = {n: Obligation(n, who, minutes) for n, who, minutes in PROFILES[kind]}
        for name, over in (d.get("obligations") or {}).items():
            over = over or {}
            if over.get("drop"):
                if not over.get("reason"):
                    raise WarrantError(f"{path.name}: dropping `{name}` needs a `reason`")
                obs.pop(name, None)
                continue
            ob = obs.get(name) or Obligation(name, over.get("who", "human"))
            ob.who = over.get("who", ob.who)
            if ob.who not in ("machine", "human"):
                raise WarrantError(f"{path.name}: `{name}.who` must be machine or human")
            ob.minutes = int(over.get("minutes", ob.minutes))
            ob.sheet = over.get("sheet", ob.sheet)
            ob.items = over.get("items", ob.items)
            obs[name] = ob
        if not obs:
            raise WarrantError(f"{path.name}: a claim needs at least one obligation")
        return Claim(
            id=str(d["id"]), title=d["title"], kind=kind, statement=d["statement"],
            importance=d.get("importance", "medium"), public=bool(d.get("public", False)),
            artifacts=list(d.get("artifacts") or []), evidence=list(d.get("evidence") or []),
            obligations=obs, path=path,
        )

    def claim(self, cid: str) -> Claim:
        if cid not in self.claims:
            raise WarrantError(f"no claim `{cid}`")
        return self.claims[cid]

    def signoffs(self, cid: str) -> list[dict]:
        p = self.signoffs_dir / f"{cid}.yml"
        return (yaml.safe_load(p.read_text()) or []) if p.exists() else []

    # ------------------------------ digests ------------------------------

    def _files(self, patterns: list[str]) -> list[Path]:
        out = []
        for pat in patterns:
            hits = sorted(glob.glob(str(self.root / pat), recursive=True))
            hits = [Path(h) for h in hits if Path(h).is_file()]
            if not hits:
                raise FileNotFoundError(pat)
            out.extend(hits)
        return out

    def digest(self, claim: Claim, obligation: str) -> str:
        """What a sign-off is bound to: the statement, every artifact of the
        claim, and the sheet of this obligation.  Any change makes the
        sign-off stale."""
        ob = claim.obligations[obligation]
        parts = ["statement:" + _sha(" ".join(claim.statement.split()).encode())]
        for f in self._files(claim.artifacts + ([ob.sheet] if ob.sheet else [])):
            parts.append(f"{f.relative_to(self.root).as_posix()}:{_sha(f.read_bytes())}")
        return _sha("\n".join(parts).encode())

    def sheet_items(self, claim: Claim, obligation: str) -> int | None:
        ob = claim.obligations[obligation]
        if ob.items:
            return int(ob.items)
        if ob.sheet and (self.root / ob.sheet).exists():
            n = len(_CHECKBOX.findall((self.root / ob.sheet).read_text()))
            return n or None
        return None

    # ------------------------------ states -------------------------------

    def states(self, claim: Claim) -> list[State]:
        signs = self.signoffs(claim.id)
        out = []
        for ob in claim.obligations.values():
            try:
                dig = self.digest(claim, ob.name)
            except FileNotFoundError as e:
                out.append(State(ob, "missing", detail=f"artifact not found: {e}"))
                continue
            mine = [s for s in signs if s.get("obligation") == ob.name]
            fresh = [s for s in mine if s.get("digest") == dig]
            if any(s.get("verdict") == "fail" for s in fresh):
                s = next(s for s in fresh if s.get("verdict") == "fail")
                out.append(State(ob, "failed", s.get("by", ""), s.get("note", "")))
                continue
            if fresh:
                s = fresh[-1]
                cov = f"sampled {s['sampled']}/{s['of']}" if s.get("sampled") else "full"
                out.append(State(ob, "discharged", s.get("by", ""), f"{s.get('date', '')} {cov}".strip()))
                continue
            machine = [e for e in claim.evidence
                       if e.get("by") == "machine" and e.get("obligation") == ob.name]
            if ob.who == "machine" and machine:
                try:
                    for e in machine:
                        self._files(list(e.get("artifacts") or []))
                except FileNotFoundError as e:
                    out.append(State(ob, "missing", detail=f"evidence not found: {e}"))
                    continue
                out.append(State(ob, "discharged", machine[-1].get("method", "machine")))
                continue
            out.append(State(ob, "stale" if mine else "open",
                             detail="signed, but the material changed since" if mine else ""))
        return out

    def reviews(self, claim: Claim) -> list[dict]:
        return [e for e in claim.evidence if e.get("by") == "reviewer"]

    def cross_examined(self, claim: Claim) -> bool:
        return any(e.get("independent") and int(e.get("open", 0)) == 0 for e in self.reviews(claim))

    def level(self, claim: Claim) -> int:
        st = self.states(claim)
        if any(s.state in ("failed", "missing") for s in st):
            return 0
        if not all(s.state == "discharged" for s in st if s.obligation.who == "machine"):
            return 0
        if not self.cross_examined(claim):
            return 1
        if not all(s.state == "discharged" for s in st):
            return 2
        digests = {ob: self.digest(claim, ob) for ob in claim.obligations}
        external = any(s.get("role") == "external" and s.get("verdict", "pass") == "pass"
                       and digests.get(s.get("obligation")) == s.get("digest")
                       for s in self.signoffs(claim.id))
        return 4 if external else 3

    # ------------------------------ writing ------------------------------

    def sign(self, cid: str, obligation: str, by: str, date: str, *, role: str = "author",
             minutes: int | None = None, verdict: str = "pass", note: str = "",
             sampled: int | None = None, of: int | None = None, seed: str | None = None) -> dict:
        claim = self.claim(cid)
        if obligation not in claim.obligations:
            raise WarrantError(f"`{cid}` has no obligation `{obligation}` "
                               f"(it has {', '.join(claim.obligations)})")
        if not by.strip():
            raise WarrantError("a sign-off needs a person's name")
        if role not in ("author", "external"):
            raise WarrantError("role must be author or external")
        if verdict not in ("pass", "fail"):
            raise WarrantError("verdict must be pass or fail")
        try:
            dig = self.digest(claim, obligation)
        except FileNotFoundError as e:
            raise WarrantError(f"cannot sign: artifact not found: {e}") from None
        rec = dict(obligation=obligation, by=by.strip(), role=role, date=date, verdict=verdict, digest=dig)
        if minutes is not None:
            rec["minutes"] = int(minutes)
        if sampled is not None:
            if not of or not 0 < sampled <= of:
                raise WarrantError("--sampled needs --of, with 0 < sampled <= of")
            rec.update(sampled=int(sampled), of=int(of))
            if seed:
                rec["seed"] = seed
        if note:
            rec["note"] = note
        records = self.signoffs(cid) + [rec]
        self.signoffs_dir.mkdir(parents=True, exist_ok=True)
        (self.signoffs_dir / f"{cid}.yml").write_text(yaml.safe_dump(records, sort_keys=False, allow_unicode=True))
        return rec

    # ------------------------------- queue -------------------------------

    def queue(self) -> list[tuple[Claim, State]]:
        """Work only a person can do, most valuable first: failed and stale
        items, then by importance, then the quickest."""
        rank = {"failed": 0, "stale": 1, "open": 2}
        todo = [(c, s) for c in self.claims.values() for s in self.states(c)
                if s.obligation.who == "human" and s.state in rank]
        todo.sort(key=lambda cs: (rank[cs[1].state], -IMPORTANCE[cs[0].importance],
                                  cs[1].obligation.minutes, cs[0].id))
        return todo

    def machine_gaps(self) -> list[tuple[Claim, str]]:
        gaps = []
        for c in self.claims.values():
            for s in self.states(c):
                if s.state == "missing":
                    gaps.append((c, f"{s.obligation.name}: {s.detail}"))
                elif s.obligation.who == "machine" and s.state != "discharged":
                    gaps.append((c, f"{s.obligation.name}: no machine evidence recorded"))
            if not self.cross_examined(c):
                open_ = [e for e in self.reviews(c) if int(e.get("open", 0))]
                gaps.append((c, "review: findings still open" if open_
                             else "review: no independent review recorded"))
        return gaps

    def violations(self) -> list[str]:
        policy = self.config.get("policy") or {}
        need_public, need_any = int(policy.get("public", 3)), int(policy.get("default", 0))
        out = []
        for c in self.claims.values():
            lvl, need = self.level(c), (need_public if c.public else need_any)
            for s in self.states(c):
                if s.state in ("failed", "missing", "stale"):
                    out.append(f"{c.id}: {s.obligation.name} is {s.state}" + (f" ({s.detail})" if s.detail else ""))
            if lvl < need:
                out.append(f"{c.id}: level {lvl} ({LEVEL_NAMES[lvl]}), policy requires {need}"
                           + (" for public claims" if c.public else ""))
        return out
