"""cribrate: machines check, a person decides what is left and signs.

  init      start using cribrate in this directory
  new       create a claim file
  run       run every check whose inputs changed
  status    where each claim stands
  inbox     the questions only a person can settle (--all: every project)
  accept / reject   decide one inbox item
  brief     the one page to read before signing
  sign      a named person signs a claim
  check     exit 1 unless every public claim is signed and nothing is stale (CI)
  report    the evidence table for all claims, in Markdown
  audit     draw a signed claim for a full manual audit, or record its outcome
"""

from __future__ import annotations

import argparse
import datetime
import secrets
import subprocess
import sys
import time
from pathlib import Path

import yaml

from . import stats
from .checks import HANDLERS
from .model import CONFIG, REQUIRED, TYPES, CribrateError, Project, covers

REGISTRY = Path.home() / ".config" / "cribrate" / "projects"

STARTERS = {
    "theorem-formal": """\
  - id: kernel
    type: lean
    dir: formal                    # the Lean project
    module: Project.Main
    theorems: [main_theorem]
    witnesses: [main_theorem_hypotheses_hold]   # a concrete object satisfying the hypotheses
    statement_files: [formal/Project/Defs.lean]
  - id: read-statement
    type: reading
    establishes: statement
    files:
      - {path: formal/Project/Defs.lean}
      - {path: formal/Project/Main.lean, lines: [10, 30]}
""",
    "theorem-prose": """\
  # A written proof is established by a person reading it, or by formalizing
  # it (then use kind: theorem-formal).  There is no shortcut that is honest.
  - id: read-proof
    type: reading
    establishes: derivation
    files: [notes/proof.md]
""",
    "empirical": """\
  - id: regenerate
    type: rerun
    run: python code/experiment.py
    produces: [data/results.csv]
  - id: registered-first
    type: git-order
    before: notes/registration.md
    after: [data/results.csv]
    frozen_until: "\\n---\\n"
    pinned: [code/experiment.py]
  - id: verdict
    type: rule
    data: {runs: data/results.csv}
    rules:
      - {name: FAIL, when: "any(r['attack'] >= r['baseline'] for r in runs)"}
    otherwise: SURVIVES
    claimed: SURVIVES
""",
    "computational": """\
  - id: tests
    type: command
    run: python -m pytest -q code
    mutate: [code/compute.py]
  - id: number
    type: values
    values:
      - {text: "78,498", run: "python code/compute.py", format: "{:,}"}
  - id: second-implementation
    type: differential
    reference: python code/reference.py {input}
    candidate: python code/compute.py {input}
    inputs: [10, 100, 1000, 5000, 30000]
    independent: "written by <whom> from the claim's sentence only"
    files: [code/reference.py]
""",
    "literature": """\
  - id: sources
    type: citation
    sources:
      - id: "arXiv:0000.00000"
        title: "Exact title as cited"
        says: "what the text attributes to this work"
        quote: "a sentence copied word for word from its abstract"
""",
}


def today() -> str:
    return datetime.date.today().isoformat()


def git_name() -> str:
    try:
        return subprocess.run(["git", "config", "user.name"], capture_output=True, text=True).stdout.strip()
    except OSError:
        return ""


def registered() -> list[Path]:
    if not REGISTRY.exists():
        return []
    return [Path(p) for p in REGISTRY.read_text().split("\n") if p.strip() and (Path(p) / CONFIG).exists()]


def cmd_init(a):
    root = Path.cwd()
    if (root / CONFIG).exists():
        raise CribrateError(f"{CONFIG} already exists")
    (root / CONFIG).write_text(f"project: {root.name}\ndir: cribrate\n"
                               "# setup: shell lines run before every command (activate an environment, set PATH)\n")
    for d in ("claims", "results", "decisions"):
        (root / "cribrate" / d).mkdir(parents=True, exist_ok=True)
    gi = root / ".gitignore"
    if ".cribrate/" not in (gi.read_text() if gi.exists() else ""):
        with gi.open("a") as fh:
            fh.write(".cribrate/\n")
    REGISTRY.parent.mkdir(parents=True, exist_ok=True)
    REGISTRY.write_text("\n".join(sorted({str(p) for p in registered()} | {str(root)})) + "\n")
    print(f"created {CONFIG} and cribrate/. Next: cribrate new <id> --kind <kind>")


def cmd_new(a):
    p = Project()
    path = p.claims_dir / f"{a.id}.yml"
    if path.exists():
        raise CribrateError(f"{path} already exists")
    p.claims_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"id: {a.id}\ntitle: {a.title or a.id}\nkind: {a.kind}\n"
        "importance: medium          # high | medium | low\n"
        "public: false               # true once it appears where others can read it\n"
        "statement: |\n  State the claim exactly as you would defend it, hypotheses included.\n\n"
        f"# Must be established for this kind: {', '.join(REQUIRED[a.kind])}.\n"
        "# Adapt the starter checks below; `cribrate run` then tells you what is missing.\nchecks:\n"
        + STARTERS[a.kind])
    print(f"wrote {path.relative_to(p.root)}")


def cmd_run(a):
    p = Project()
    claims = [p.claim(a.claim)] if a.claim else list(p.claims.values())
    failed = False
    for c in claims:
        for chk in c.checks:
            if a.only and chk["id"] != a.only:
                continue
            state = p.check_state(c, chk)
            if state["status"] == "missing":
                print(f"  MISSING   {c.id}/{chk['id']}: {state['summary']}")
                failed = True
                continue
            if state["result"] is not None and not a.force:
                continue
            t0 = time.time()
            before = p.check_digest(c, chk)                 # what is about to be checked
            try:
                res = HANDLERS[chk["type"]](p, c, chk)
            except Exception as e:                          # an error of the run is never a verdict
                print(f"  ERROR     {c.id}/{chk['id']}: {type(e).__name__}: {e}")
                failed = True
                continue
            try:
                changed = p.check_digest(c, chk) != before
            except FileNotFoundError:
                changed = True
            if changed:
                print(f"  ERROR     {c.id}/{chk['id']}: its inputs changed while it was running; run it again")
                failed = True
                continue
            res["escalations"] = p.key_escalations(c, chk, res.get("escalations") or [])
            res.update(digest=before, ran=today(), seconds=round(time.time() - t0, 1))
            p.save_result(c.id, chk["id"], res)
            print(f"  {res['status'].upper():9} {c.id}/{chk['id']}: {res['summary']}")
            failed |= res["status"] in ("fail", "vacuous")
    n = len(p.inbox())
    print(f"\n{n} item(s) in the inbox." if n else "\nNothing for a person to decide.")
    return 1 if failed else 0


def cmd_status(a):
    p = Project()
    for c in ([p.claim(a.claim)] if a.claim else p.claims.values()):
        st = p.states(c)
        print(f"{c.id}  [{c.kind}, {c.importance}{', public' if c.public else ''}]  {p.stage(c).upper()}"
              f"  (about {p.human_minutes(c):g} min of your time left)")
        print(f"    {c.title}")
        for ob, e in p.evidence(c, st).items():
            mark = "ok  " if e["done"] else "OPEN"
            how = ", ".join(e["classes"]) or "nothing establishes this"
            print(f"    {mark} {ob:12} {how}  [{', '.join(e['checks'])}]")
        for cid, s in st.items():
            if s["status"] != "pass":
                print(f"         - {cid}: {s['status']}: {s['summary']}")
        print()


def _print_item(e, prefix=""):
    print(f"{prefix}[{e['key']}] {e['claim']} / {e['check']}  (about {e.get('minutes', 2):g} min)")
    print(f"    {e['question']}")
    for line in (e.get("context") or "").split("\n"):
        if line:
            print(f"      {line}")
    print()


def cmd_inbox(a):
    roots = registered() if a.all else [None]
    total = 0.0
    for root in roots:
        try:
            p = Project(root)
        except CribrateError as e:
            print(f"{root}: {e}")
            continue
        items = p.inbox()
        if a.all and items:
            print(f"== {p.config.get('project', p.root.name)} ({p.root}) ==\n")
        for e in items:
            if a.minutes and total + e.get("minutes", 2) > a.minutes and total:
                continue
            total += e.get("minutes", 2)
            _print_item(e)
    if total:
        print(f"About {total:g} min. Decide with: cribrate accept KEY --note \"why\"   or   cribrate reject KEY")
    else:
        print("Inbox empty.")


def cmd_decide(a):
    p = Project()
    d = p.decide(a.key, a.cmd, a.by or git_name(), today(), a.note or "", a.seconds)
    c = p.claim(d["claim"])
    print(f"{d['decision']}ed by {d['by']}: {d['claim']} / {d['check']}  -> claim is {p.stage(c)}")
    if d["decision"] == "reject":
        print("The claim now fails. Fix it, then `cribrate run`.")


def brief(p: Project, c) -> str:
    st = p.states(c)
    ev = p.evidence(c, st)
    L = [f"# Brief: {c.title}", "", f"`{c.id}` · {c.kind} · {'public' if c.public else 'not public'} · "
         f"stage: **{p.stage(c)}**", "", "## The claim", "", "> " + c.statement.strip().replace("\n", "\n> "), "",
         "## What establishes it", "", "| Obligation | Evidence | Check | Result |", "|---|---|---|---|"]
    for ob, e in ev.items():
        if not e["checks"]:
            L.append(f"| {ob} | **none** | | **nothing establishes this** |")
        for cid in e["checks"]:
            s = st[cid]
            L.append(f"| {ob} | {TYPES[c.check(cid)['type']][1]} | `{cid}` | "
                     f"{'' if s['status'] == 'pass' else '**' + s['status'].upper() + '** '}{s['summary']} |")
    extra = [chk for chk in c.checks if not set(covers(chk)) & set(c.requires)]
    for chk in extra:
        s = st[chk["id"]]
        L.append(f"| (additional) | {TYPES[chk['type']][1]} | `{chk['id']}` | {s['status']}: {s['summary']} |")
    decided = [(cid, d) for cid, s in st.items() for d in s["decided"]]
    L += ["", "## Decided by a person", ""]
    L += [f"- `{cid}` {d['decision']}ed by {d['by']} on {d['date']}: {d['question']} "
          f"{'Reason: ' + d['note'] if d.get('note') else ''}" for cid, d in decided] or ["Nothing."]
    open_ = [(cid, e) for cid, s in st.items() for e in s["open"]]
    if open_:
        L += ["", "## Still open", ""] + [f"- `{cid}` [{e['key']}] {e['question']}" for cid, e in open_]
    L += ["", "## Choices made in the claim file that narrow what was checked", ""]
    L += [f"- {x}" for x in p.choices(c)] or ["None."]
    notes = [n for s in st.values() if s["result"] for n in s["result"].get("notes") or []]
    L += ["", "## What the checks above do not establish", ""]
    L += [f"- {n}" for n in dict.fromkeys(notes)]
    L += ["- That the claim matters, is new, or is the right claim to make.",
          "- Anything about files not listed in the claim file."]
    sigs = p.signatures(c, st)
    L += ["", "## Signatures", ""]
    L += [f"- {s['by']} ({s['relation']}), {s['date']}" + (f", {s['minutes']} min" if s.get("minutes") else "")
          for s in sigs] or ["Not signed." + ("" if p.blockers(c, st) else f" To sign: `cribrate sign {c.id}`")]
    return "\n".join(L) + "\n"


def cmd_brief(a):
    p = Project()
    text = brief(p, p.claim(a.claim))
    if a.output:
        Path(a.output).write_text(text)
        print(f"wrote {a.output}")
    else:
        print(text)


def cmd_sign(a):
    p = Project()
    s = p.sign(a.claim, a.by or git_name(), today(), a.relation, a.minutes, a.note or "")
    print(f"signed by {s['by']} ({s['relation']}): {a.claim} ({s['digest'][:12]})")
    print("The signature lapses if the statement, a checked file, a check or a decision changes.")


def cmd_check(a):
    p = Project()
    bad = p.violations()
    for line in bad:
        print("FAIL", line)
    if not bad:
        print(f"ok: {len(p.claims)} claim(s); every public claim is signed and nothing is stale")
    return 1 if bad else 0


def cmd_report(a):
    p = Project()
    L = [f"# Verification record: {p.config.get('project', p.root.name)}", "",
         "Generated by `cribrate report`. For each claim: what had to be established, the kind of",
         "evidence that established it, and whether a named person has signed. A result or a",
         "signature counts only while the content it was given for is unchanged.", "",
         "| Claim | Kind | Established by | Open | Signed |", "|---|---|---|---|---|"]
    for c in p.claims.values():
        st = p.states(c)
        ev = p.evidence(c, st)
        done = "; ".join(f"{ob}: {', '.join(e['classes'])}" for ob, e in ev.items() if e["done"]) or "nothing yet"
        open_ = ", ".join(ob for ob, e in ev.items() if not e["done"]) or "none"
        sig = "; ".join(f"{s['by']} ({s['relation']}), {s['date']}" for s in p.signatures(c, st)) \
            if p.stage(c) == "signed" else "no"
        L.append(f"| {c.title}{' (public)' if c.public else ''} | {c.kind} | {done} | {open_} | {sig} |")
    audits = p.audits()
    L += ["", "## How often a full manual audit agreed with a signature", ""]
    if audits:
        k, n = sum(a_["agree"] for a_ in audits), len(audits)
        lo = stats.lower_bound(k, n)
        L.append(f"{k} of {n} audited claims agreed (true agreement rate at least {lo:.0%} at 95% confidence).")
    else:
        L.append("No audits recorded yet. Until there are, the reliability of this record is unmeasured.")
    text = "\n".join(L) + "\n"
    if a.output:
        Path(a.output).write_text(text)
        print(f"wrote {a.output}")
    else:
        print(text)


def cmd_audit(a):
    p = Project()
    if a.claim is None:
        done = {x["digest"] for x in p.audits()}
        pool = [c for c in p.claims.values() if p.stage(c) == "signed" and p.claim_digest(c) not in done]
        if not pool:
            raise CribrateError("no signed claim is waiting for an audit")
        c = secrets.choice(pool)
        print(f"Audit `{c.id}` in full, by hand, without looking at the brief: {c.title}")
        print(f"Then: cribrate audit {c.id} --agree | --disagree --note \"what was wrong\"")
        return 0
    if a.agree == a.disagree:
        raise CribrateError("give exactly one of --agree and --disagree")
    r = p.add_audit(a.claim, a.agree, a.by or git_name(), today(), a.minutes, a.note or "")
    print(f"audit recorded: {a.claim}, {'agrees' if r['agree'] else 'DISAGREES'} with the signature")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="cribrate", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init").set_defaults(f=cmd_init)
    s = sub.add_parser("new"); s.add_argument("id"); s.add_argument("--kind", choices=list(REQUIRED), required=True)
    s.add_argument("--title"); s.set_defaults(f=cmd_new)
    s = sub.add_parser("run"); s.add_argument("claim", nargs="?"); s.add_argument("--only", metavar="CHECK")
    s.add_argument("--force", action="store_true"); s.set_defaults(f=cmd_run)
    s = sub.add_parser("status"); s.add_argument("claim", nargs="?"); s.set_defaults(f=cmd_status)
    s = sub.add_parser("inbox"); s.add_argument("--all", action="store_true")
    s.add_argument("--minutes", type=float, help="fit the list into this much time"); s.set_defaults(f=cmd_inbox)
    for name in ("accept", "reject"):
        s = sub.add_parser(name); s.add_argument("key"); s.add_argument("--note"); s.add_argument("--by")
        s.add_argument("--seconds", type=int); s.set_defaults(f=cmd_decide)
    s = sub.add_parser("brief"); s.add_argument("claim"); s.add_argument("-o", "--output"); s.set_defaults(f=cmd_brief)
    s = sub.add_parser("sign"); s.add_argument("claim"); s.add_argument("--by")
    s.add_argument("--relation", default="author", help="author, co-author, outside reader, ...")
    s.add_argument("--minutes", type=int); s.add_argument("--note"); s.set_defaults(f=cmd_sign)
    sub.add_parser("check").set_defaults(f=cmd_check)
    s = sub.add_parser("report"); s.add_argument("-o", "--output"); s.set_defaults(f=cmd_report)
    s = sub.add_parser("audit"); s.add_argument("claim", nargs="?"); s.add_argument("--agree", action="store_true")
    s.add_argument("--disagree", action="store_true"); s.add_argument("--by"); s.add_argument("--minutes", type=int)
    s.add_argument("--note"); s.set_defaults(f=cmd_audit)
    a = ap.parse_args(argv)
    try:
        return a.f(a) or 0
    except (CribrateError, yaml.YAMLError) as e:
        print(f"cribrate: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
