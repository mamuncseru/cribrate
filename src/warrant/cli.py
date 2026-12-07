"""Command line: init, new, status, queue, sample, sign, check, report, estimate."""

from __future__ import annotations

import argparse
import datetime
import secrets
import random
import subprocess
import sys
from pathlib import Path

import yaml

from . import stats
from .model import CONFIG, IMPORTANCE, LEVEL_NAMES, PROFILES, Project, WarrantError

MARK = {"discharged": "ok", "open": "OPEN", "stale": "STALE", "failed": "FAILED", "missing": "MISSING"}

CLAIM_TEMPLATE = """\
id: {id}
title: {title}
kind: {kind}
importance: medium          # high | medium | low
public: false               # true once it appears anywhere others can read it
statement: |
  State the claim exactly as you would defend it, hypotheses included.

# Files the claim rests on (proofs, code, data, the page that states it).
# A sign-off is bound to their content: change one and the sign-off goes stale.
artifacts: []

# What machines and reviewers have established.  Examples:
#   - {{obligation: derivation, by: machine, method: "lean 4", artifacts: [formal/Main.lean]}}
#   - {{obligation: execution, by: machine, method: "pytest, 14 tests", artifacts: [code/test_x.py]}}
#   - {{by: reviewer, reviewer: "second model, artifacts only", independent: true, findings: 3, open: 0}}
evidence: []

# Obligations for this kind: {obligations}.
# Adjust here: attach the sheet a person works through, change the time
# estimate, add an obligation, or drop one with a reason.
obligations: {{}}
"""


def _git_name() -> str:
    try:
        return subprocess.run(["git", "config", "user.name"], capture_output=True, text=True).stdout.strip()
    except OSError:
        return ""


def cmd_init(a):
    root = Path.cwd()
    if (root / CONFIG).exists():
        raise WarrantError(f"{CONFIG} already exists")
    (root / CONFIG).write_text(
        f"project: {root.name}\n"
        "claims: warrant/claims\nsignoffs: warrant/signoffs\n"
        "# Lowest level a claim may have: public claims, and all others.\n"
        "policy:\n  public: 3\n  default: 0\n")
    for d in ("warrant/claims", "warrant/signoffs", "warrant/sheets"):
        (root / d).mkdir(parents=True, exist_ok=True)
    print(f"created {CONFIG} and warrant/. Next: warrant new <id> --kind <kind>")


def cmd_new(a):
    p = Project()
    path = p.claims_dir / f"{a.id}.yml"
    if path.exists():
        raise WarrantError(f"{path} already exists")
    obs = ", ".join(f"{n} ({who})" for n, who, _ in PROFILES[a.kind]) or "none, list your own"
    p.claims_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(CLAIM_TEMPLATE.format(id=a.id, title=a.title or a.id, kind=a.kind, obligations=obs))
    print(f"wrote {path.relative_to(p.root)}")


def cmd_status(a):
    p = Project()
    claims = [p.claim(a.claim)] if a.claim else list(p.claims.values())
    for c in claims:
        lvl = p.level(c)
        print(f"{c.id}  [{c.kind}, {c.importance}{', public' if c.public else ''}]  "
              f"level {lvl}: {LEVEL_NAMES[lvl]}")
        print(f"    {c.title}")
        for s in p.states(c):
            who = f"{s.by}" if s.by else s.obligation.who
            extra = f"  {s.detail}" if s.detail else ""
            print(f"    {MARK[s.state]:8} {s.obligation.name:12} {who}{extra}")
        revs = p.reviews(c)
        if revs:
            for e in revs:
                ind = "independent" if e.get("independent") else "not independent"
                print(f"    review   {e.get('reviewer', '?')} ({ind}): "
                      f"{e.get('findings', 0)} findings, {e.get('open', 0)} open")
        else:
            print("    review   none recorded")
        print()


def cmd_queue(a):
    p = Project()
    todo = p.queue()
    budget = a.hours * 60 if a.hours else None
    spent, shown = 0, 0
    print("For you (only a person can do these):")
    for c, s in todo:
        ob = s.obligation
        if budget is not None and spent + ob.minutes > budget and shown:
            continue
        spent += ob.minutes
        shown += 1
        sheet = f"  -> {ob.sheet}" if ob.sheet else ""
        print(f"  {shown:2}. {ob.minutes:4} min  {c.id} / {ob.name}  [{s.state}, {c.importance}]{sheet}")
    if not shown:
        print("  nothing open.")
    total = sum(s.obligation.minutes for _, s in todo)
    print(f"\n  listed {spent} min; whole backlog {total} min ({total / 60:.1f} h) in {len(todo)} items")
    gaps = p.machine_gaps()
    if gaps:
        print("\nNot for you (machine or reviewer work still missing):")
        for c, g in gaps:
            print(f"  - {c.id}: {g}")


def cmd_sample(a):
    p = Project()
    c = p.claim(a.claim)
    if a.obligation not in c.obligations:
        raise WarrantError(f"`{c.id}` has no obligation `{a.obligation}`")
    total = a.of or p.sheet_items(c, a.obligation)
    if not total:
        raise WarrantError("cannot tell how many items there are: give --of N, set `items`, "
                           "or use `- [ ]` checkboxes in the sheet")
    always = sorted({int(x) for x in a.always.split(",")} if a.always else set())
    if any(not 1 <= i <= total for i in always):
        raise WarrantError(f"--always items must be between 1 and {total}")
    rest = [i for i in range(1, total + 1) if i not in always]
    n = min(a.n, len(rest))
    seed = a.seed or secrets.token_hex(8)
    drawn = sorted(random.Random(seed).sample(rest, n))
    print(f"{c.id} / {a.obligation}: {total} items")
    if always:
        print(f"  always check (flagged as risky): {', '.join(map(str, always))}")
    print(f"  random sample, seed {seed}: {', '.join(map(str, drawn))}")
    if n:
        d = stats.defect_bound(n, len(rest))
        print(f"  if all {n} sampled items are right: at most {d} of the other "
              f"{len(rest) - n} unflagged items are wrong (95% confidence)")
    print(f"  then: warrant sign {c.id} {a.obligation} --sampled {n + len(always)} --of {total} --seed {seed}")


def cmd_sign(a):
    p = Project()
    by = a.by or _git_name()
    rec = p.sign(a.claim, a.obligation, by, a.date or datetime.date.today().isoformat(),
                 role=a.role, minutes=a.minutes, verdict="fail" if a.fail else "pass",
                 note=a.note or "", sampled=a.sampled, of=a.of, seed=a.seed)
    c = p.claim(a.claim)
    lvl = p.level(c)
    print(f"recorded: {rec['by']} {rec['verdict']} {a.claim} / {a.obligation} ({rec['digest'][:12]})")
    print(f"{a.claim} is now level {lvl}: {LEVEL_NAMES[lvl]}")


def cmd_check(a):
    p = Project()
    bad = p.violations()
    for line in bad:
        print("FAIL", line)
    if not bad:
        print(f"ok: {len(p.claims)} claims meet the policy")
    return 1 if bad else 0


def cmd_report(a):
    p = Project()
    lines = [f"# Verification status: {p.config.get('project', p.root.name)}", "",
             "Generated by `warrant report`. Levels are computed from the recorded",
             "evidence and sign-offs; a sign-off counts only while the material it",
             "was given for is unchanged.", "",
             "| Claim | Kind | Level | Machine | Independent review | Person | Open for a person |",
             "|---|---|---|---|---|---|---|"]
    for c in p.claims.values():
        st = p.states(c)
        lvl = p.level(c)
        mach = [s for s in st if s.obligation.who == "machine"]
        hum = [s for s in st if s.obligation.who == "human"]
        cell = lambda ss: ", ".join(f"{s.obligation.name}: {s.by or MARK[s.state]}"
                                    if s.state == "discharged" else f"{s.obligation.name}: **{MARK[s.state]}**"
                                    for s in ss) or "n/a"
        revs = p.reviews(c)
        rev = "; ".join(f"{e.get('reviewer', '?')} ({e.get('findings', 0)} found, {e.get('open', 0)} open)"
                        for e in revs if e.get("independent")) or "none"
        open_min = sum(s.obligation.minutes for s in hum if s.state != "discharged")
        lines.append(f"| {c.title}{' (public)' if c.public else ''} | {c.kind} | {lvl} {LEVEL_NAMES[lvl]} "
                     f"| {cell(mach)} | {rev} | {cell(hum)} | {open_min} min |")
    lines += ["", "Levels: 0 asserted, 1 machine-supported, 2 cross-examined, 3 attested by a",
              "named person, 4 attested by a person other than the author.", ""]
    text = "\n".join(lines)
    if a.output:
        Path(a.output).write_text(text)
        print(f"wrote {a.output}")
    else:
        print(text)


def cmd_estimate(a):
    if a.what == "sample":
        n, total = a.numbers[:2] if len(a.numbers) == 2 else _bad("sample N_CHECKED N_TOTAL")
        d = stats.defect_bound(n, total)
        print(f"{n} of {total} checked at random, none wrong: at most {d} of the {total} are wrong (95%).")
        print(f"to rule out more than 1 wrong you would need a clean sample of {stats.sample_size(total, 1)}.")
    elif a.what == "two-reviewers":
        n1, n2, both = a.numbers if len(a.numbers) == 3 else _bad("two-reviewers N1 N2 BOTH")
        r = stats.two_reviewers(n1, n2, both)
        print(f"found {r['found']} distinct errors; estimated total {r['estimated_total']:.1f}; "
              f"estimated still unfound {r['estimated_remaining']:.1f}.")
        if both == 0:
            print("no overlap between the reviewers: the estimate is unreliable, treat it as 'many'.")
    else:
        planted, caught, real = a.numbers if len(a.numbers) == 3 else _bad("seeded PLANTED CAUGHT REAL_FOUND")
        r = stats.seeded(planted, caught, real)
        if r["estimated_total"] is None:
            print("the reviewer caught none of the planted errors: its silence carries no information.")
        else:
            print(f"detection rate {r['detection_rate']:.0%}; estimated real errors {r['estimated_total']:.1f}; "
                  f"estimated still unfound {r['estimated_remaining']:.1f}.")


def _bad(usage):
    raise WarrantError(f"usage: warrant estimate {usage}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="warrant", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init", help="start using warrant in this directory").set_defaults(f=cmd_init)
    s = sub.add_parser("new", help="create a claim file")
    s.add_argument("id"); s.add_argument("--kind", choices=list(PROFILES), required=True)
    s.add_argument("--title"); s.set_defaults(f=cmd_new)
    s = sub.add_parser("status", help="every claim, its obligations and its level")
    s.add_argument("claim", nargs="?"); s.set_defaults(f=cmd_status)
    s = sub.add_parser("queue", help="what a person should check next")
    s.add_argument("--hours", type=float, help="fit the list into this much time"); s.set_defaults(f=cmd_queue)
    s = sub.add_parser("sample", help="draw the items to check from a sheet")
    s.add_argument("claim"); s.add_argument("obligation")
    s.add_argument("-n", type=int, default=5); s.add_argument("--of", type=int)
    s.add_argument("--always", help="comma-separated items that must be checked"); s.add_argument("--seed")
    s.set_defaults(f=cmd_sample)
    s = sub.add_parser("sign", help="record that a person checked an obligation")
    s.add_argument("claim"); s.add_argument("obligation")
    s.add_argument("--by", help="default: git user.name"); s.add_argument("--role", default="author",
                                                                           choices=["author", "external"])
    s.add_argument("--minutes", type=int); s.add_argument("--note"); s.add_argument("--date")
    s.add_argument("--fail", action="store_true", help="record that the check found the claim wrong")
    s.add_argument("--sampled", type=int); s.add_argument("--of", type=int); s.add_argument("--seed")
    s.set_defaults(f=cmd_sign)
    sub.add_parser("check", help="exit 1 if a claim is below the policy (for CI)").set_defaults(f=cmd_check)
    s = sub.add_parser("report", help="status table in Markdown")
    s.add_argument("-o", "--output"); s.set_defaults(f=cmd_report)
    s = sub.add_parser("estimate", help="sample | two-reviewers | seeded")
    s.add_argument("what", choices=["sample", "two-reviewers", "seeded"])
    s.add_argument("numbers", type=int, nargs="+"); s.set_defaults(f=cmd_estimate)
    a = ap.parse_args(argv)
    try:
        return a.f(a) or 0
    except (WarrantError, ValueError, yaml.YAMLError) as e:
        print(f"warrant: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
