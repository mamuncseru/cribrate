"""Projects, claims, results, decisions, signatures.

A claim lists checks.  Machines run them.  A check passes, fails, is found
*vacuous* (it could not have failed), or leaves *escalations*: specific
questions for a person.  There is no score.  What is reported for a claim
is, per obligation, what kind of evidence discharged it, and whether a
named person has signed the resulting brief.  Results, decisions and
signatures are bound to content digests and lapse when the content changes.
"""

from __future__ import annotations

import glob
import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

import yaml

CONFIG = "cribrate.yml"
IMPORTANCE = {"high": 3, "medium": 2, "low": 1}

# What must be established for each kind of claim.
REQUIRED = {
    "theorem-formal": ["derivation", "statement", "assumptions"],
    "theorem-prose": ["derivation"],
    "empirical": ["execution", "protocol", "analysis"],
    "computational": ["execution", "fidelity"],
    "literature": ["sources"],
}
# What each check type can establish, and the class of evidence it gives.
# Fixed here on purpose: a claim file cannot say that a check covers more.
TYPES = {
    "lean": (["derivation", "assumptions"], "proof kernel"),
    "command": (["execution"], "executed"),
    "rerun": (["execution"], "re-executed"),
    "values": (["execution"], "recomputed"),
    "rule": (["analysis"], "recomputed"),
    "git-order": (["protocol"], "version history"),
    "differential": (["fidelity"], "independent recomputation"),
    "citation": (["sources"], "registry lookup"),
    "quote": (["sources"], "text match"),
    "reading": (["statement", "derivation", "fidelity", "sources", "analysis"], "read by a person"),
}
# Options by which the author's side narrows or loosens a check.  Each use
# is printed on the brief, so that it is the signer's choice and not a silent one.
LOOSENERS = {"lines", "max", "allow_axioms", "build", "tolerance", "title_threshold", "inplace", "allow_constructs"}


class CribrateError(Exception):
    pass


def sha(data: bytes | str) -> str:
    return hashlib.sha256(data.encode() if isinstance(data, str) else data).hexdigest()


def norm(text: str) -> str:
    return " ".join(str(text).split())


def escalation(check_id: str, basis: str, question: str, context: str = "", minutes: float = 2) -> dict:
    """`basis` identifies the point at issue independently of line numbers,
    so a decision survives edits elsewhere in the file."""
    return dict(key=sha(f"{check_id}\n{norm(basis)}")[:10], question=question, context=context, minutes=minutes)


@dataclass
class Claim:
    id: str
    title: str
    kind: str
    statement: str
    importance: str = "medium"
    public: bool = False
    artifacts: list[str] = field(default_factory=list)
    checks: list[dict] = field(default_factory=list)
    requires: list[str] = field(default_factory=list)
    waived: dict[str, str] = field(default_factory=dict)
    path: Path | None = None

    def check(self, check_id: str) -> dict:
        for c in self.checks:
            if c["id"] == check_id:
                return c
        raise CribrateError(f"`{self.id}` has no check `{check_id}`")


def find_root(start: Path | None = None) -> Path:
    here = (start or Path.cwd()).resolve()
    for d in [here, *here.parents]:
        if (d / CONFIG).exists():
            return d
    raise CribrateError(f"no {CONFIG} found here or above; run `cribrate init`")


def covers(check: dict) -> list[str]:
    can = TYPES[check["type"]][0]
    if check["type"] == "lean":
        return ["derivation"] + (["assumptions"] if check.get("witnesses") else [])
    if check["type"] == "reading":
        want = check.get("establishes")
        if want not in can:
            raise CribrateError(f"reading check `{check['id']}`: `establishes` must be one of {', '.join(can)}")
        return [want]
    return list(can)


class Project:
    def __init__(self, root: Path | None = None):
        self.root = find_root(root)
        self.config = yaml.safe_load((self.root / CONFIG).read_text()) or {}
        base = self.config.get("dir", "cribrate")
        self.claims_dir = self.root / base / "claims"
        self.results_dir = self.root / base / "results"
        self.decisions_dir = self.root / base / "decisions"
        self.audits_file = self.root / base / "audits.yml"
        self.work = self.root / ".cribrate"
        self.claims = {c.id: c for c in map(self._load, sorted(self.claims_dir.glob("*.yml")))}

    # ------------------------------ loading ------------------------------

    def _load(self, path: Path) -> Claim:
        d = yaml.safe_load(path.read_text()) or {}
        for key in ("id", "title", "kind", "statement"):
            if not d.get(key):
                raise CribrateError(f"{path.name}: missing `{key}`")
        if d["kind"] not in REQUIRED:
            raise CribrateError(f"{path.name}: unknown kind `{d['kind']}` (use one of {', '.join(REQUIRED)})")
        if d.get("importance", "medium") not in IMPORTANCE:
            raise CribrateError(f"{path.name}: importance must be high, medium or low")
        checks, seen = list(d.get("checks") or []), set()
        for c in checks:
            if not c.get("id") or c.get("type") not in TYPES:
                raise CribrateError(f"{path.name}: every check needs an `id` and a `type` among {', '.join(TYPES)}")
            if c["id"] in seen:
                raise CribrateError(f"{path.name}: duplicate check id `{c['id']}`")
            seen.add(c["id"])
            covers(c)
        waived = {k: str(v or "") for k, v in (d.get("waive") or {}).items()}
        if any(not v.strip() for v in waived.values()):
            raise CribrateError(f"{path.name}: a waiver needs a reason")
        return Claim(id=str(d["id"]), title=d["title"], kind=d["kind"], statement=d["statement"],
                     importance=d.get("importance", "medium"), public=bool(d.get("public", False)),
                     artifacts=list(d.get("artifacts") or []), checks=checks,
                     requires=[o for o in REQUIRED[d["kind"]] if o not in waived], waived=waived, path=path)

    def claim(self, cid: str) -> Claim:
        if cid not in self.claims:
            raise CribrateError(f"no claim `{cid}`")
        return self.claims[cid]

    # ------------------------------ digests ------------------------------

    def files(self, patterns: list[str]) -> list[Path]:
        out = []
        for pat in patterns:
            hits = [Path(h) for h in sorted(glob.glob(str(self.root / pat), recursive=True))
                    if Path(h).is_file() and ".lake" not in Path(h).parts]
            if not hits:
                raise FileNotFoundError(pat)
            out.extend(hits)
        return out

    def check_inputs(self, claim: Claim, check: dict) -> list[str]:
        from .checks import HANDLERS
        handler = HANDLERS[check["type"]]
        extra = handler.inputs(check) if getattr(handler, "inputs", None) else []
        return sorted(set(list(claim.artifacts) + extra))

    def check_digest(self, claim: Claim, check: dict) -> str:
        parts = ["statement:" + sha(norm(claim.statement)),
                 "spec:" + sha(json.dumps(check, sort_keys=True, default=str)),
                 "setup:" + sha(str(self.config.get("setup", "")))]
        for f in self.files(self.check_inputs(claim, check)):
            parts.append(f"{f.relative_to(self.root).as_posix()}:{sha(f.read_bytes())}")
        return sha("\n".join(parts))

    # ------------------------- results and decisions ----------------------

    def results(self, cid: str) -> dict:
        p = self.results_dir / f"{cid}.json"
        return json.loads(p.read_text()) if p.exists() else {}

    def save_result(self, cid: str, check_id: str, result: dict) -> None:
        all_ = self.results(cid)
        all_[check_id] = result
        self.results_dir.mkdir(parents=True, exist_ok=True)
        (self.results_dir / f"{cid}.json").write_text(
            json.dumps(all_, indent=1, sort_keys=True, ensure_ascii=False) + "\n")

    def record(self, cid: str) -> dict:
        p = self.decisions_dir / f"{cid}.yml"
        d = (yaml.safe_load(p.read_text()) or {}) if p.exists() else {}
        d.setdefault("decisions", [])
        d.setdefault("signatures", [])
        return d

    def _save_record(self, cid: str, rec: dict) -> None:
        self.decisions_dir.mkdir(parents=True, exist_ok=True)
        (self.decisions_dir / f"{cid}.yml").write_text(yaml.safe_dump(rec, sort_keys=False, allow_unicode=True))

    # ------------------------------ states -------------------------------

    def check_state(self, claim: Claim, check: dict) -> dict:
        """status: pass | fail | vacuous | escalated | pending | stale | missing"""
        blank = dict(result=None, open=[], decided=[])
        try:
            dig = self.check_digest(claim, check)
        except FileNotFoundError as e:
            return dict(blank, status="missing", summary=f"file not found: {e}")
        res = self.results(claim.id).get(check["id"])
        if not res:
            return dict(blank, status="pending", summary="not run yet")
        if res.get("digest") != dig:
            return dict(blank, status="stale", summary="inputs changed since it ran")
        status = res["status"]
        by_key = {d["key"]: d for d in self.record(claim.id)["decisions"]}
        esc = res.get("escalations") or []
        open_ = [e for e in esc if e["key"] not in by_key]
        decided = [dict(e, **by_key[e["key"]]) for e in esc if e["key"] in by_key]
        if status in ("pass", "escalated"):
            status = ("fail" if any(d["decision"] == "reject" for d in decided)
                      else "escalated" if open_ else "pass")
        return dict(status=status, summary=res.get("summary", ""), result=res, open=open_, decided=decided)

    def states(self, claim: Claim) -> dict[str, dict]:
        return {c["id"]: self.check_state(claim, c) for c in claim.checks}

    def evidence(self, claim: Claim, states: dict | None = None) -> dict[str, dict]:
        """Per required obligation: the covering checks, the classes of
        evidence, and whether it is discharged (at least one covering check
        and every covering check passing)."""
        states = states or self.states(claim)
        out = {}
        for ob in claim.requires:
            cs = [c for c in claim.checks if ob in covers(c)]
            out[ob] = dict(checks=[c["id"] for c in cs],
                           classes=sorted({TYPES[c["type"]][1] for c in cs}),
                           done=bool(cs) and all(states[c["id"]]["status"] == "pass" for c in cs))
        return out

    def choices(self, claim: Claim) -> list[str]:
        """Everything by which the claim file narrows what is checked."""
        out = [f"obligation `{ob}` waived: {why}" for ob, why in claim.waived.items()]
        for c in claim.checks:
            for k in sorted(LOOSENERS & set(c)):
                out.append(f"check `{c['id']}` sets `{k}: {c[k]}`")
            for f in c.get("mutate") or []:
                if isinstance(f, dict) and f.get("lines"):
                    out.append(f"check `{c['id']}` mutates only lines {f['lines']} of {f['path']}")
        return out

    def blockers(self, claim: Claim, states: dict | None = None) -> list[str]:
        states = states or self.states(claim)
        out = [f"check `{i}` is {s['status']}: {s['summary']}" for i, s in states.items() if s["status"] != "pass"]
        out += [f"nothing establishes `{ob}`" for ob, e in self.evidence(claim, states).items() if not e["checks"]]
        return out

    def claim_digest(self, claim: Claim, states: dict | None = None) -> str:
        states = states or self.states(claim)
        parts = [sha(norm(claim.statement)), sha(json.dumps(self.choices(claim)))]
        for cid, s in sorted(states.items()):
            parts.append(f"{cid}:{s['status']}:{(s['result'] or {}).get('digest', '')}")
            parts += sorted(f"{d['key']}:{d['decision']}" for d in s["decided"])
        return sha("\n".join(parts))

    def signatures(self, claim: Claim, states: dict | None = None) -> list[dict]:
        dig = self.claim_digest(claim, states)
        return [s for s in self.record(claim.id)["signatures"] if s.get("digest") == dig]

    def stage(self, claim: Claim) -> str:
        """open | ready (all checks pass, awaiting signature) | signed"""
        st = self.states(claim)
        if self.blockers(claim, st):
            return "open"
        return "signed" if self.signatures(claim, st) else "ready"

    # ------------------------------ people -------------------------------

    def inbox(self) -> list[dict]:
        items = []
        for c in self.claims.values():
            for cid, s in self.states(c).items():
                for e in s["open"]:
                    items.append(dict(e, claim=c.id, check=cid, importance=c.importance))
        items.sort(key=lambda e: (-IMPORTANCE[e["importance"]], e["claim"], e["check"]))
        return items

    def decide(self, key: str, decision: str, by: str, date: str, note: str = "",
               seconds: int | None = None) -> dict:
        if decision not in ("accept", "reject"):
            raise CribrateError("decision must be accept or reject")
        if not by.strip():
            raise CribrateError("a decision needs a person's name")
        if decision == "accept" and not note.strip():
            raise CribrateError("accepting needs a reason (--note): why is this not a defect?")
        hits = [e for e in self.inbox() if e["key"].startswith(key)]
        if len(hits) != 1:
            raise CribrateError(f"`{key}` matches {len(hits)} open items; see `cribrate inbox`")
        e = hits[0]
        rec = self.record(e["claim"])
        d = dict(key=e["key"], check=e["check"], decision=decision, by=by.strip(), date=date)
        if note:
            d["note"] = note
        if seconds is not None:
            d["seconds"] = int(seconds)
        rec["decisions"].append(d)
        self._save_record(e["claim"], rec)
        return dict(d, claim=e["claim"])

    def sign(self, cid: str, by: str, date: str, relation: str = "author", minutes: int | None = None,
             note: str = "") -> dict:
        claim = self.claim(cid)
        if not by.strip():
            raise CribrateError("a signature needs a person's name")
        st = self.states(claim)
        blockers = self.blockers(claim, st)
        if blockers:
            raise CribrateError("cannot sign yet:\n  " + "\n  ".join(blockers))
        s = dict(by=by.strip(), relation=relation, date=date, digest=self.claim_digest(claim, st))
        if minutes is not None:
            s["minutes"] = int(minutes)
        if note:
            s["note"] = note
        rec = self.record(cid)
        rec["signatures"].append(s)
        self._save_record(cid, rec)
        return s

    def human_minutes(self, claim: Claim) -> float:
        st = self.states(claim)
        todo = sum(e.get("minutes", 2) for s in st.values() for e in s["open"])
        # a reading that has not been run yet is still time the person owes
        todo += sum(c.get("minutes", 10) for c in claim.checks
                    if c["type"] == "reading" and st[c["id"]]["status"] in ("pending", "stale"))
        return todo + (0 if self.stage(claim) == "signed" else 3)

    def violations(self) -> list[str]:
        out = []
        for c in self.claims.values():
            for cid, s in self.states(c).items():
                if s["status"] in ("fail", "vacuous", "missing", "stale"):
                    out.append(f"{c.id}: check `{cid}` is {s['status']} ({s['summary']})")
            if c.public and self.stage(c) != "signed":
                out.append(f"{c.id}: public but not signed (stage: {self.stage(c)})")
        return out

    # ------------------------------- audits -------------------------------

    def audits(self) -> list[dict]:
        return (yaml.safe_load(self.audits_file.read_text()) or []) if self.audits_file.exists() else []

    def add_audit(self, cid: str, agree: bool, by: str, date: str, minutes: int | None, note: str) -> dict:
        claim = self.claim(cid)
        if self.stage(claim) != "signed":
            raise CribrateError("only a signed claim can be audited")
        a = dict(claim=cid, agree=bool(agree), by=by, date=date, digest=self.claim_digest(claim))
        if minutes is not None:
            a["minutes"] = int(minutes)
        if note:
            a["note"] = note
        self.audits_file.parent.mkdir(parents=True, exist_ok=True)
        self.audits_file.write_text(yaml.safe_dump(self.audits() + [a], sort_keys=False, allow_unicode=True))
        return a
