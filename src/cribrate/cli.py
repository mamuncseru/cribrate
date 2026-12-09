"""cribrate: machines check, a person decides what is left and signs.

Every day
  status    where each claim stands (also what `cribrate` alone shows)
  run       run every check whose content changed
  next      answer the waiting questions, one per screen
  brief     the one page to read before signing
  sign      sign a claim under your name
  scan      check a report's numbers against run outputs (no setup needed)

Setting up
  init      start using cribrate in this folder
  new       create a claim file
  lint      check the claim files without running anything
  identity  your name and signing key
  agents    instructions for AI assistants working in this project
  words     what the terms mean

For scripts and readers
  inbox     list the waiting questions (--all: every project on this machine)
  answer    answer one question:  cribrate answer CLAIM#N WORD -m "reason"
  verify    check a record offline, without running anything
  check     exit 1 if a claim fails or a public claim is unsigned (for CI)
  report    the evidence table for all claims, in Markdown
  audit     draw a signed claim for a full manual audit, or record its outcome

Exit status: 0 fine; 1 a claim fails; 2 wrong usage or configuration, or a
check could not be run; 3 questions are waiting (only with --strict).
`--plain` turns colour off; `--json` on status, inbox, brief, verify, check.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import shlex
import subprocess
import sys
import time
from pathlib import Path

import yaml

from . import __version__, render, signing, stats, words
from .checks import HANDLERS
from .model import (CONFIG, NO, PROSE, QUESTION_KINDS, REQUIRED, TYPES, UNSURE, YES, CribrateError, Project, covers,
                    find_root)
from .render import minutes, state, style, table, wrap

# The kinds `next --kind` and `inbox --kind` accept.
QUESTION_KIND_NAMES = sorted({QUESTION_KINDS.get(t, t) for t in TYPES})

REGISTRY = Path(os.environ.get("CRIBRATE_HOME", Path.home() / ".config" / "cribrate")) / "projects"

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



def _write(path, text: str) -> None:
    """Write text as UTF-8 with LF line endings, whatever the platform's locale."""
    Path(path).write_text(text, encoding="utf-8", newline="\n")

def out(text: str = "") -> None:
    print(text)


def emit(data) -> None:
    print(json.dumps(data, indent=1, ensure_ascii=False, default=str))


def registered() -> list[Path]:
    if not REGISTRY.exists():
        return []
    return [Path(p) for p in REGISTRY.read_text(encoding="utf-8").split("\n") if p.strip() and (Path(p) / CONFIG).exists()]


def claim_word(st: dict) -> str:
    """One word for a claim: the worst thing that is true of it."""
    have = {s["status"] for s in st["checks"].values()}
    for w in ("fail", "vacuous", "missing", "error", "out of date"):
        if w in have:
            return w
    if "pending" in have:
        return "pending"
    if "ask" in have:
        return "ask"
    return st["stage"]                                  # open (a need has no check) | ready | signed


def person(s: dict) -> str:
    return f"{s['name']} ({', '.join(x for x in (s.get('relation'), s['how']) if x)})"


def next_step(p: Project) -> str:
    if p.errors:
        return "cribrate lint        (a claim file has an error)"
    if not p.claims:
        return "cribrate new         (create the first claim)"
    sts = {c.id: p.state(c) for c in p.claims.values()}
    stale = [i for i, st in sts.items()
             if {"pending", "out of date", "error"} & {s["status"] for s in st["checks"].values()}]
    if stale:
        return "cribrate run         (" + (f"{len(stale)} claims have" if len(stale) > 1 else f"`{stale[0]}` has") \
               + " checks to run)"
    broken = [(i, k) for i, st in sts.items() for k, s in st["checks"].items()
              if s["status"] in ("fail", "vacuous", "missing")]
    if broken:
        return f"fix what `{broken[0][0]}/{broken[0][1]}` reports (cribrate status {broken[0][0]}), then: cribrate run"
    waiting = [q for q in p.inbox() if q["state"] != UNSURE]
    if waiting:
        return f"cribrate next        ({len(waiting)} question{'s' * (len(waiting) > 1)}, about " \
               f"{minutes(sum(q['minutes'] for q in waiting))})"
    ready = [i for i, st in sts.items() if st["stage"] == "ready"]
    if ready:
        return f"cribrate brief {ready[0]}    (read it, then: cribrate sign {ready[0]})"
    parked = [q for q in p.inbox() if q["state"] == UNSURE]
    if parked:
        return f"cribrate inbox       ({len(parked)} question{'s' * (len(parked) > 1)} set aside as unsure)"
    gaps = [i for i, st in sts.items() if st["stage"] == "open"]
    if gaps:
        return f"cribrate status {gaps[0]}   (something it needs has no check)"
    return "nothing to do; every claim is signed"


def footer(p: Project) -> None:
    out()
    out(style("Next: ", "bold") + next_step(p))


# ------------------------------ setting up ------------------------------

def cmd_welcome(a):
    try:
        find_root()
    except CribrateError:
        out(f"cribrate {__version__}: machines check, a person decides what is left and signs.\n")
        out("This folder is not a cribrate project yet.\n")
        out("  1. cribrate init                    in the top folder of your project")
        out("  2. cribrate new                     describe the first claim and its checks")
        out("  3. cribrate run                     then `cribrate` alone shows what is left for you")
        out("\n`cribrate --help` lists every command; `cribrate words` explains the terms.")
        return 0
    return cmd_status(a)


def cmd_init(a):
    root = Path.cwd()
    if (root / CONFIG).exists():
        raise CribrateError(f"{CONFIG} already exists here")
    _write((root / CONFIG), f"schema: 1\nproject: {root.name}\ndir: cribrate\n"
                               "# setup: shell lines run before every command (activate an environment, set PATH)\n")
    (root / "cribrate" / "claims").mkdir(parents=True, exist_ok=True)
    gi = root / ".gitignore"
    if ".cribrate/" not in (gi.read_text(encoding="utf-8") if gi.exists() else ""):
        with gi.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(".cribrate/\n")
    REGISTRY.parent.mkdir(parents=True, exist_ok=True)
    _write(REGISTRY, "\n".join(sorted({str(p) for p in registered()} | {str(root)})) + "\n")
    out(f"Created {CONFIG} and cribrate/claims/.")
    if not signing.identity().get("name"):
        out("Tell cribrate who you are:  cribrate identity --name \"Your Name\"")
    out("\n" + style("Next: ", "bold") + "cribrate new")


def ask(prompt: str, default: str = "") -> str:
    v = input(f"{prompt}{f' [{default}]' if default else ''}: ").strip()
    return v or default


def cmd_new(a):
    p = Project(strict=False)
    kinds = list(REQUIRED)
    if (not a.id or not a.kind) and not sys.stdin.isatty():
        raise CribrateError("usage: cribrate new ID --kind " + "|".join(kinds))
    cid = a.id or ask("Short id for the claim (letters, digits, dashes)")
    if not cid or not all(ch.isalnum() or ch in "-_" for ch in cid):
        raise CribrateError("a claim id is made of letters, digits, dashes and underscores")
    kind = a.kind
    if not kind:
        out("What kind of claim is it?")
        hint = {"theorem-formal": "a theorem with a Lean proof", "theorem-prose": "a theorem with a written proof",
                "empirical": "an experiment with a rule fixed in advance", "computational": "a number or output of code",
                "literature": "what other works say"}
        for i, k in enumerate(kinds, 1):
            out(f"  {i}. {k:15} {hint[k]}")
        pick = ask("Number", "1")
        if not pick.isdigit() or not 1 <= int(pick) <= len(kinds):
            raise CribrateError("pick one of the numbers shown")
        kind = kinds[int(pick) - 1]
    title = a.title or (ask("Title, as a reader would see it", cid) if sys.stdin.isatty() and not a.id else cid)
    public = (ask("Is it already public (paper, site)? y/n", "n").lower().startswith("y")
              if sys.stdin.isatty() and not a.id else False)
    path = p.claims_dir / f"{cid}.yml"
    if path.exists():
        raise CribrateError(f"{path.relative_to(p.root).as_posix()} already exists")
    p.claims_dir.mkdir(parents=True, exist_ok=True)
    _write(path,
        f"id: {cid}\ntitle: {json.dumps(title, ensure_ascii=False)}\nkind: {kind}\n"
        "importance: medium          # high | medium | low\n"
        f"public: {'true' if public else 'false'}               # true once it appears where others can read it\n"
        "statement: |\n  State the claim exactly as you would defend it, hypotheses included.\n\n"
        f"# A {kind} claim needs: {', '.join(REQUIRED[kind])}.\n"
        "# Adapt the starter checks below; `cribrate lint` tells you what is missing.\nchecks:\n"
        + STARTERS[kind])
    out(f"Wrote {path.relative_to(p.root).as_posix()}. Edit the statement and the checks.")
    out("\n" + style("Next: ", "bold") + "cribrate lint")


def pythonpath_warnings(environ=None) -> list[str]:
    """PYTHONPATH entries that depend on the folder a command runs in.  Check
    commands inherit PYTHONPATH (it is recorded with each result), so with
    `.` on it a project module can shadow the standard library or another
    package, and a check can import different code from different folders."""
    value = (os.environ if environ is None else environ).get("PYTHONPATH")
    if not value:
        return []
    rel = [e or "(empty: the current folder)" for e in value.split(os.pathsep)
           if not e or not Path(e).is_absolute()]
    if not rel:
        return []
    return [f"PYTHONPATH contains {', '.join(dict.fromkeys(rel))}, relative to wherever a command runs. "
            "Check commands inherit it, so what they import depends on the folder they run in, and a "
            "project module can shadow a standard one. Remove it, or use absolute paths."]


def project_pythonpath_warnings(p: Project) -> list[str]:
    """`pythonpath_warnings` for the environment each check's commands
    actually get (after `env:` and an `env` launcher), naming the checks
    concerned; for the project's own environment if no check runs code."""
    from .model import RUNS_CODE
    by_value: dict[str, list[str]] = {}
    checks = [(c, chk) for c in p.claims.values() for chk in c.checks if chk["type"] in RUNS_CODE]
    for c, chk in checks or [(None, None)]:
        env = p.child_environment(chk)
        value = env.get("PYTHONPATH") if os.name != "nt" else next(
            (v for k, v in env.items() if k.upper() == "PYTHONPATH"), None)
        if value is not None:
            by_value.setdefault(value, []).append(f"{c.id}/{chk['id']}" if c else "")
    found = []
    for value, who in by_value.items():
        for w in pythonpath_warnings({"PYTHONPATH": value}):
            named = [x for x in who if x]
            found.append(w + (f" (checks: {', '.join(named[:3])}{' and more' if len(named) > 3 else ''})"
                            if named and len(named) < len(checks) else ""))
    return found


def cmd_lint(a):
    p = Project(strict=False)
    errors, notes = list(p.errors) + p.path_problems(), []
    for c in p.claims.values():
        st = p.state(c)
        name = c.path.name
        errors += [f"{name}: check `{k}`: {s['summary']}" for k, s in st["checks"].items() if s["status"] == "missing"]
        errors += [f"{name}: nothing establishes `{ob}`; add a check that can ("
                   + ", ".join(t for t, (can, _) in TYPES.items() if ob in can) + "), or skip it with a reason under `waive:`"
                   for ob, e in st["needs"].items() if not e["checks"]]
        notes += [f"{name}: {n}" for n in st["narrowed"]]
    for e in errors:
        out(wrap(e, 7, style("error", "bad")))
    for w in project_pythonpath_warnings(p):
        out(wrap(w, 7, style("warn", "bad")))
    skip = p.ignored()
    for c in p.claims.values():
        for chk in c.checks:
            h = HANDLERS[chk["type"]]
            try:
                named = p.files([f.rstrip("?") + "?" for f in (h.inputs(chk) if getattr(h, "inputs", None) else [])])
            except CribrateError:
                continue
            for f in sorted({f.relative_to(p.root).as_posix() for f in named} & skip):
                out(wrap(f"{c.path.name}: check `{chk['id']}` reads {f}, which cribrate.yml ignores; it is an input "
                         "of this check all the same", 7, style("note", "dim")))
    for n in notes:
        out(wrap(n, 7, style("note", "dim")))
    if notes:
        out(wrap("Notes are options that make a check cover less. They are printed on the brief.", 7))
    if not errors:
        out(f"{len(p.claims)} claim file{'s' * (len(p.claims) != 1)} read without error.")
        out("\n" + style("Next: ", "bold") + next_step(p))
    return 2 if errors else 0


def cmd_identity(a):
    ident = signing.identity()
    if a.name or a.key:
        key = a.key or ident.get("key")
        if a.key and not Path(a.key).expanduser().exists():
            raise CribrateError(f"no key file at {a.key}")
        signing.save_identity(a.name or ident.get("name") or "", key)
        ident = signing.identity()
    out("name: " + (ident.get("name") or '(not set: cribrate identity --name "Your Name")'))
    if ident.get("key"):
        try:
            line = signing.public_line(Path(ident["key"]))
        except signing.SigningError as e:
            raise CribrateError(str(e)) from None
        fp = signing.fingerprint(signing.public_blob(line))
        out(f"key:  {ident['key']}  ({line.split()[0]}, {fp})")
        if a.enroll:
            p = Project()
            if not ident.get("name"):
                raise CribrateError("set your name first: cribrate identity --name \"Your Name\"")
            if p.signers and fp in p.signers:
                out(f"Already in {p.signers_file.relative_to(p.root).as_posix()} as {p.signers[fp]['name']}.")
            else:
                with p.signers_file.open("a", encoding="utf-8", newline="\n") as fh:
                    fh.write(f"{ident['name'].replace(' ', '_')} {' '.join(line.split()[:2])}\n")
                out(wrap(f"Added to {p.signers_file.relative_to(p.root).as_posix()}. From now on only signed records by listed "
                         "keys count in this project. Commit the file; readers should confirm the fingerprint "
                         "above with you by another channel."))
    else:
        out("key:  (none: your answers and signatures are recorded as an unsigned name)")
        out(wrap("To sign with a key: cribrate identity --key ~/.ssh/id_ed25519   then   cribrate identity --enroll", 6))
        if a.enroll:
            raise CribrateError("set a key first")


def cmd_words(a):
    out(words.GLOSSARY.rstrip())


def cmd_agents(a):
    if a.action in ("install", "print"):
        return cmd_agents_setup(a)
    if not a.write:
        out(words.AGENTS.rstrip())
        return 0
    path = Path(a.write)
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    if words.BEGIN in text and words.END in text:
        text = text[:text.index(words.BEGIN)] + words.AGENTS.rstrip("\n") + text[text.index(words.END) + len(words.END):]
    else:
        text = text + ("\n" if text and not text.endswith("\n\n") else "") + words.AGENTS
    _write(path, text)
    out(f"Wrote the cribrate section of {a.write}.")


def cmd_agents_setup(a):
    """`cribrate agents install|print --for ...`: connect assistants at user level (design 5.6)."""
    from . import install
    targets = [t.strip() for t in (a.targets or "").split(",") if t.strip()]
    if not targets:
        raise CribrateError(f"name the assistants with --for, e.g. --for claude,codex "
                            f"(install: {', '.join(install.INSTALLABLE)}; print: {', '.join(install.PRINTABLE)})")
    try:
        command = install.server_command(a.launcher)
        if a.action == "print":
            for t in targets:
                if len(targets) > 1:
                    out(style(f"== {t} ==", "bold"))
                out(install.snippet(t, command).rstrip())
                out()
            out("Next: paste the above into the assistant's settings, then restart it.")
            return 0
        todo = [c for c in install.plan(targets, command=command) if c.changed]
        if not todo:
            out("Already installed; nothing to change.")
            out()
            out("Next: restart the assistant, then ask it to run scan_report on one of your reports.")
            return 0
        for c in todo:
            out(style(c.what, "bold"))
            out(c.diff().rstrip())
            out()
        if not a.yes:
            out(f"This was a dry run; nothing was written. {len(todo)} file{'s' * (len(todo) > 1)} would change.")
            out()
            if "claude" in targets:                     # Claude Code rewrites ~/.claude.json while it runs
                out("Quit Claude Code first: it rewrites ~/.claude.json while it runs.")
            out("Next: cribrate agents install --for " + ",".join(targets) + " --yes   (to write them)")
            return 0
        for c, backup in install.apply(todo):
            out(f"Wrote {c.path}" + (f" (the old file is in {backup.name})" if backup else ""))
        out()
        hint = "quit and restart Claude Code" if "claude" in targets else "restart the assistant"
        out(f"Next: {hint}, then ask it to run scan_report on one of your reports.")
        return 0
    except install.InstallError as e:
        raise CribrateError(str(e)) from None


def cmd_mcp(a):
    from . import mcp_server
    if not mcp_server.sdk_available():
        raise CribrateError(mcp_server.MISSING_SDK)
    return mcp_server.serve()


# -------------------------------- running --------------------------------

def cmd_run(a):
    p = Project()
    claims = [p.claim(a.claim)] if a.claim else list(p.claims.values())
    failed = errored = False
    ran = 0

    def line(word, c, chk, text):
        out(wrap(f"{c.id}/{chk['id']}: {text}", 16, "  " + state(word, 14)))

    with p.lock():
        for c in claims:
            for chk in c.checks:
                if a.only and chk["id"] != a.only:
                    continue
                s = p.state(c)["checks"][chk["id"]]
                if s["status"] == "missing":
                    line("missing", c, chk, s["summary"])
                    failed = True
                    continue
                if s["results"] and not a.force:            # an ERROR has no results: it runs again
                    continue
                t0 = time.time()
                p.refresh()
                before = p.subject(c, chk)                  # what is about to be checked
                try:
                    res = HANDLERS[chk["type"]](p, c, chk)
                except Exception as e:                      # an error of the run is never a verdict
                    message = str(e) if isinstance(e, CribrateError) else f"{type(e).__name__}: {e}"
                    line("error", c, chk, message)
                    errored = True
                    # Recorded, so that its machine time is counted; an ERROR record is never a verdict.
                    try:
                        p.refresh()
                        p.add_result(c, chk, before, dict(status="error", summary=message), time.time() - t0)
                    except (OSError, CribrateError):        # e.g. a file it reads is gone: nothing to record
                        pass
                    continue
                p.refresh()
                try:
                    changed = p.subject(c, chk) != before
                except FileNotFoundError:
                    changed = True
                if changed:
                    line("error", c, chk, "its files changed while it was running; nothing recorded. Run it again.")
                    errored = True
                    continue
                p.add_result(c, chk, before, res, time.time() - t0)
                ran += 1
                line(res["status"], c, chk, res["summary"])
                failed |= res["status"] in ("fail", "vacuous")
    p.refresh()
    if not ran and not failed and not errored:
        out("Every check is up to date; nothing was run. (`--force` runs them anyway.)")
    for c in claims:
        for s in p.state(c)["lapsed"]:
            out(wrap(f"{c.id}: the signature by {s['name']} no longer applies: {s['why']}.", 2))
    footer(p)
    return 1 if failed else 2 if errored else 0


# -------------------------------- reading --------------------------------

def status_data(p: Project, claims) -> list[dict]:
    data = []
    for c in claims:
        st = p.state(c)
        data.append(dict(
            id=c.id, title=c.title, kind=c.kind, public=c.public, state=claim_word(st), stage=st["stage"],
            digest=st["digest"], minutes=p.human_minutes(c),
            needs={k: dict(how=v["how"], checks=v["checks"], done=v["done"]) for k, v in st["needs"].items()},
            checks={k: dict(status=s["status"], summary=s["summary"], environment_changed=s["env_changed"])
                    for k, s in st["checks"].items()},
            questions=[dict(id=q["ref"], check=q["check"], state=q["state"], question=q["question"],
                            minutes=q["minutes"]) for q in st["questions"]],
            signed=[dict(name=s["name"], how=s["how"], fingerprint=s["fingerprint"], relation=s["relation"],
                         at=s["at"]) for s in st["signed"]],
            lapsed=[dict(name=s["name"], why=s["why"]) for s in st["lapsed"]],
            narrowed=st["narrowed"], problems=st["problems"]))
    return data


def cmd_status(a):
    p = Project(strict=False)
    claim = getattr(a, "claim", None)
    claims = [p.claim(claim)] if claim else list(p.claims.values())
    if getattr(a, "json", False):
        emit(dict(project=p.config.get("project", p.root.name), errors=p.errors, claims=status_data(p, claims)))
        return 0
    for e in p.errors:
        out(wrap(e, 7, style("error", "bad")))
    if claim:
        show_claim(p, claims[0])
    elif claims:
        order = ["fail", "vacuous", "missing", "error", "out of date", "pending", "ask", "open", "ready", "signed"]
        rows, details = [], []
        for c in sorted(claims, key=lambda c: order.index(claim_word(p.state(c)))):
            st = p.state(c)
            waiting = sum(q["state"] in ("open", UNSURE, "conflict") for q in st["questions"])
            rows.append([c.id + (" (public)" if c.public else ""), c.kind, render.STATE[claim_word(st)][0],
                         f"{sum(v['done'] for v in st['needs'].values())} of {len(st['needs'])}",
                         str(waiting) if waiting else "-",
                         "-" if st["stage"] == "signed" else minutes(p.human_minutes(c))])
            for k, s in st["checks"].items():
                if s["status"] not in ("pass", "ask"):
                    details.append(wrap(f"{c.id}/{k}: {s['summary']}", 16, "  " + state(s["status"], 14)))
            details += [wrap(f"{c.id}: the signature by {s['name']} no longer applies: {s['why']}.", 2)
                        for s in st["lapsed"]]
            details += [wrap(f"{c.id}: {x}", 2) for x in st["problems"]]
        word = {v[0]: k for k, v in render.STATE.items()}
        out(table(["CLAIM", "KIND", "STATE", "NEEDS MET", "QUESTIONS", "YOUR TIME"], rows,
                  {2: lambda cell: style(cell, render.STATE[word[cell.strip()]][1])}))
        if details:
            out()
            out("\n".join(details))
    if p.signers is None and claims and not claim:
        out()
        out(style(wrap("Names in this project are typed, not signed (no cribrate/signers file)."), "dim"))
    if p.legacy:
        out(style(wrap(f"cribrate/{' and cribrate/'.join(p.legacy)} hold files of an earlier version. They are "
                       "not read any more and can be deleted."), "dim"))
    footer(p)
    return 0


def show_claim(p: Project, c) -> None:
    st = p.state(c)
    out(style(c.title, "bold"))
    out(f"{c.id} · {c.kind} · {'public' if c.public else 'not public'} · {state(claim_word(st))}")
    out()
    out(style("NEEDS", "dim"))
    for ob, e in st["needs"].items():
        how = ", ".join(e["how"]) or "nothing establishes this"
        out(wrap(f"{ob}: {how}" + (f"  [{', '.join(e['checks'])}]" if e["checks"] else ""), 10,
                 "  " + (style("met", "good") if e["done"] else style("not met", "warn"))))
    for ob, why in c.waived.items():
        out(wrap(f"{ob}: {why}", 10, "  " + style("skipped", "warn")))
    out()
    out(style("CHECKS", "dim"))
    for k, s in st["checks"].items():
        out(wrap(f"{k}: {s['summary']}", 16, "  " + state(s["status"], 14)))
        if s["env_changed"]:
            out(wrap("the setup lines or toolchain files changed since it ran", 16))
    if st["questions"]:
        out()
        out(style("QUESTIONS", "dim"))
        label = {"open": "waiting", UNSURE: "unsure", "conflict": "opposite answers", YES: None, NO: None}
        for q in st["questions"]:
            said = label[q["state"]] or f"{q['answers'][q['state'] == NO]}, {p.who(q['records'][0])['name']}"
            out(wrap(f"{q['ref']}  {said}: {q['question']}", 4))
    out()
    for s in st["signed"]:
        out(f"Signed by {person(s)}, {s['at'][:10]}.")
    for s in st["lapsed"]:
        out(wrap(f"The signature by {s['name']} no longer applies: {s['why']}."))
    for x in st["problems"]:
        out(wrap(x))
    if not st["signed"]:
        out(f"Not signed. About {minutes(p.human_minutes(c))} of your time left.")


def show_context(text: str) -> None:
    """Lay out what a check attached to its question: code variants with
    the difference marked, files to read one per line, labelled text."""
    lines = [l for l in (text or "").split("\n") if l.strip()]
    i = 0
    while i < len(lines):
        l = lines[i]
        if l.startswith("as written:"):
            others = []
            while i + 1 < len(lines) and lines[i + 1].startswith("also passes:"):
                i += 1
                others.append(lines[i].split(":", 1)[1].strip())
            out()
            out(render.variants(l.split(":", 1)[1].strip(), others))
        elif l.startswith("Read: "):
            out(style("  Read", "dim"))
            rows = [x.rsplit(" lines ", 1) for x in l[6:].split("; ")]
            w = max(len(r[0]) for r in rows)
            for r in rows:
                out(f"    {r[0].ljust(w)}" + (f"   lines {r[1]}" if len(r) > 1 else ""))
        elif l.split(":", 1)[0] in ("attributed", "quotation"):
            rows = []
            while i < len(lines) and lines[i].split(":", 1)[0] in ("attributed", "quotation"):
                k, v = lines[i].split(":", 1)
                rows.append((k, v.strip()))
                i += 1
            i -= 1
            out(render.pairs(rows, 2))
        else:
            out(wrap(l, 2))
        i += 1


def show_question(q: dict, counter: str = "", commands: bool = True) -> None:
    yes, no = (w.replace(" ", "-") for w in q["answers"])
    out(style(q["ref"], "bold") + style(f"   check {q['check']} · about {minutes(q['minutes'])}"
                                         + (f" · {counter}" if counter else ""), "dim"))
    out(style("─" * render.width(), "dim"))
    out()
    out(wrap(q["question"], 2))
    out()
    show_context(q.get("context") or "")
    if q["state"] == UNSURE:
        why = q["records"][0]["body"].get("reason")
        out()
        out(wrap("Set aside as unsure" + (f": {why}" if why else "."), 2))
    if q["state"] == "conflict":
        out()
        out(wrap("People gave opposite answers. A new answer settles it.", 2))
    if commands:
        out()
        out(f"  {style('Answer', 'dim')}  {style(yes, 'bold')} (with a reason)  ·  {style(no, 'bold')}  ·  {style('unsure', 'bold')}")
    out()
    out()


def cmd_inbox(a):
    if a.question:
        p = Project(strict=False)
        q = p.find_question(a.question)
        if a.json:
            emit(dict(id=q["ref"], check=q["check"], state=q["state"], question=q["question"],
                      context=q["context"], minutes=q["minutes"], answers=q["answers"] + ["unsure"]))
            return 0
        show_question(q, commands=q["state"] in ("open", UNSURE, "conflict"))
        return 0
    roots = registered() if a.all else [None]
    total, shown, data, first = 0.0, 0, [], None
    for root in roots:
        try:
            p = Project(root, strict=False)
        except CribrateError as e:
            out(f"{root}: {e}")
            continue
        items = by_kind(p.inbox(), a.kind)
        if a.json:
            data += [dict(project=str(p.root), id=q["ref"], check=q["check"], kind=q.get("kind"), state=q["state"],
                          question=q["question"],
                          context=q["context"], minutes=q["minutes"], answers=q["answers"] + ["unsure"])
                     for q in items]
            continue
        if a.minutes:
            fit, used = [], 0.0
            for q in items:
                if used + q["minutes"] <= a.minutes or not fit:
                    fit.append(q)
                    used += q["minutes"]
            items = fit
        if not items:
            continue
        if a.all:
            out(style(f"{p.config.get('project', p.root.name)}  ({p.root})", "bold"))
            out()
        if len(items) > 1:                              # the list first, then each in full
            label = {"open": "waiting", UNSURE: "set aside", "conflict": "opposite answers"}
            room = max(20, render.width() - 2 - sum(max(len(str(x)) for x in col) + 2 for col in (
                [q["ref"] for q in items], [minutes(q["minutes"]) for q in items], [label[q["state"]] for q in items])))
            out(table(["QUESTION", "TIME", "STATE", ""],
                      [[q["ref"], minutes(q["minutes"]), label[q["state"]],
                        q["question"] if len(q["question"]) <= room else q["question"][:room - 1].rstrip() + "…"]
                       for q in items]))
            out()
            out()
        for q in items:
            total += q["minutes"]
            shown += 1
            first = first or q
            show_question(q)
    if a.json:
        emit(data)
        return 0
    if shown:
        yes = first["answers"][0].replace(" ", "-")
        out(f"{shown} question{'s' * (shown > 1)}, about {minutes(total)}.")
        out()
        out(render.pairs([("One at a time", "cribrate next"),
                          ("Or directly", f"cribrate answer {first['ref']} {yes} -m \"your reason\"")], 2))
    else:
        out("No questions are waiting.")
    if not a.all:
        footer(p)
    return 0


def by_kind(items: list[dict], kinds: list[str] | None) -> list[dict]:
    """`--kind`: only questions of these kinds, in the order the kinds are
    given, and the shortest first within a kind.  Without it, unchanged."""
    if not kinds:
        return items
    order = {k: i for i, k in enumerate(dict.fromkeys(kinds))}
    return sorted((q for q in items if q.get("kind") in order),
                  key=lambda q: (order[q["kind"]], q["state"] == UNSURE, q["minutes"]))


def cmd_next(a):
    p = Project()
    items = by_kind(p.inbox(), a.kind)
    if not items:
        out("No questions are waiting" + (f" of the kind{'s' * (len(a.kind) > 1)} {', '.join(a.kind)}." if a.kind
                                          else "."))
        footer(p)
        return 0
    budget, later = a.minutes, []
    if budget is not None:                  # only questions whose estimate still fits in the time given
        fit, used = [], 0.0
        for q in items:
            if used + q["minutes"] <= budget:
                fit.append(q)
                used += q["minutes"]
            else:
                later.append(q)
        items = fit
        if not items:
            out(wrap(f"No question fits in {minutes(budget)}: the shortest of the {len(later)} waiting needs about "
                     f"{minutes(min(q['minutes'] for q in later))}. See `cribrate inbox`."))
            return 0
    if not sys.stdin.isatty():
        show_question(items[0], f"1 of {len(items)}")
        out(wrap("This is not a terminal, so nothing is asked here. Answer with: "
                 f"cribrate answer {items[0]['ref']} WORD -m \"reason\""))
        return 0
    done, start = 0, time.time()
    for i, q in enumerate(items, 1):
        if budget is not None and (time.time() - start) / 60 + q["minutes"] > budget:
            later += items[i - 1:]              # the time actually spent counts too
            break
        show_question(q, f"{i} of {len(items)}", commands=False)
        yes, no = q["answers"]
        t0 = time.time()
        while True:
            k = input(f"  y = {yes}   n = {no}   u = unsure   o = open the file   s = skip   q = stop  > ").strip().lower()
            if k == "o":
                if not q.get("look"):
                    out("  There is no file to open for this question.")
                    continue
                path, ln = q["look"][0]
                subprocess.call([*shlex.split(os.environ.get("EDITOR", "vi")), f"+{ln}", str(p.root / path)])
                continue
            if k in ("y", "n", "u", "s", "q"):
                break
        if k == "q":
            break
        if k == "s":
            out()
            continue
        reason = input("  Reason (it is printed on the brief)" + ("" if k == "y" else ", or Enter for none") + ": ").strip()
        while k == "y" and not reason:
            reason = input(f"  `{yes}` needs a reason: ").strip()
        p.answer(q["ref"], {"y": YES, "n": NO, "u": UNSURE}[k], reason, seconds=int(time.time() - t0))
        done += 1
        out(f"  Recorded: {q['ref']} {dict(y=yes, n=no, u='unsure')[k]}.\n")
    out(f"{done} answer{'s' * (done != 1)} recorded.")
    if later:
        out(wrap(f"{len(later)} question{'s' * (len(later) != 1)} would not fit in {minutes(budget)} "
                 f"(about {minutes(sum(q['minutes'] for q in later))}); they wait for another session."))
    footer(p)
    return 0


def cmd_answer(a):
    p = Project()
    rec = p.answer(a.question, a.word, a.reason or "", a.by, a.seconds)
    c = p.claim(rec["claim"])
    w = p.who(rec)
    out(f"Recorded: {rec['ref']} {rec['body']['word']}, by {w['name']} ({w['how']}).")
    if rec["body"]["answer"] == NO:
        out(wrap(f"`{c.id}` now fails. Change the work or add the missing test, then run again."))
    if rec["body"]["answer"] == UNSURE:
        out("The question stays unresolved and is shown as such on the brief.")
    footer(p)


def cmd_gone(a):
    raise CribrateError(f"`{a.cmd}` was replaced: cribrate answer CLAIM#N WORD -m \"reason\"  (or: cribrate next)")


def brief(p: Project, c) -> str:
    st = p.state(c)
    L = [f"# Brief: {c.title}", "",
         f"`{c.id}` · {c.kind} · {'public' if c.public else 'not public'} · **{render.STATE[claim_word(st)][0]}**", "",
         "## The claim", "", "> " + c.statement.strip().replace("\n", "\n> "), "",
         "## What machines established", ""]
    machine = [f"- **{ob}**, by {TYPES[c.check(k)['type']][1]} (`{k}`): {st['checks'][k]['summary']}"
               for ob, e in st["needs"].items() for k in e["checks"]
               if st["checks"][k]["status"] == "pass" and c.check(k)["type"] != "reading"]
    L += machine or ["Nothing."]
    L += ["", "## What a person decided", ""]
    said = []
    for q in st["questions"]:
        for r in q["records"]:
            if r["body"]["answer"] != UNSURE:
                w = p.who(r)
                said.append(f"- {q['ref']} (`{q['check']}`): **{r['body']['word']}**, {w['name']} ({w['how']}), "
                            f"{r['at'][:10]}. {q['question']}" + (f" Reason: {r['body']['reason']}" if r["body"].get("reason") else ""))
    L += said or ["Nothing."]
    L += ["", "## What nothing established", ""]
    gaps = [f"- **{ob}**: " + ("no check covers it." if not e["checks"] else
                               "not established yet (" + ", ".join(f"`{k}` {PROSE[st['checks'][k]['status']]}" for k in e["checks"]
                                                                     if st["checks"][k]["status"] != "pass") + ").")
            for ob, e in st["needs"].items() if not e["done"]]
    gaps += [f"- **{ob}**: skipped, with the reason: {why}" for ob, why in c.waived.items()]
    gaps += [f"- {q['ref']} is {'set aside as unsure' if q['state'] == UNSURE else 'answered both ways' if q['state'] == 'conflict' else 'waiting for an answer'}: {q['question']}"
             for q in st["questions"] if q["state"] in ("open", UNSURE, "conflict")]
    notes = [n for s in st["checks"].values() for r in s["results"] for n in r["body"].get("notes") or []]
    gaps += [f"- {n}" for n in dict.fromkeys(notes)]
    gaps += ["- That the claim matters, is new, or is the right claim to make.",
             "- Anything about files the claim file does not name."]
    L += gaps
    narrowed = [n for n in st["narrowed"] if "is skipped" not in n]
    L += ["", "## Where the claim file narrows a check", ""] + ([f"- {x}" for x in narrowed] or ["Nowhere."])
    L += ["", "---", "", "## Every check", "", "| Needs | How | Check | Result |", "|---|---|---|---|"]
    for chk in c.checks:
        s = st["checks"][chk["id"]]
        for_ = ", ".join(o for o in covers(chk) if o in c.requires) or "(additional)"
        L.append(f"| {for_} | {TYPES[chk['type']][1]} | `{chk['id']}` | "
                 f"{'' if s['status'] == 'pass' else '**' + render.STATE[s['status']][0] + '** '}{s['summary']}"
                 f"{' (setup or toolchain changed since)' if s['env_changed'] else ''} |")
    L += ["", "## Signatures", ""]
    L += [f"- {person(s)}, {s['at'][:10]}" + (f", {s['minutes']} min" if s.get("minutes") else "")
          + (f", key {s['fingerprint']}" if s["fingerprint"] else "") for s in st["signed"]]
    L += [f"- No longer applies: {s['name']}, {s['at'][:10]} ({s['why']})" for s in st["lapsed"]]
    if not st["signed"]:
        L.append("Not signed." + ("" if st["blockers"] else f" To sign: `cribrate sign {c.id}`"))
    t = p.time_spent(c)
    h, q = t["person"], t["questions"]
    L += ["", f"Time recorded: machines {_secs(t['machine']['seconds'])} on "
              f"{t['checks']['settled_by_machine']} check(s) that needed no person; {q['reached_a_person']} "
              f"question(s) reached a person, {_secs(h['answer_seconds'])} measured"
              + (f" ({h['answers_untimed']} answer(s) untimed)" if h["answers_untimed"] else "")
              + f"; {q['open']} open."]
    if p.signers is None:
        L += ["", "Names on this page are typed, not signed: the project has no signers file."]
    return "\n".join(L) + "\n"


def cmd_brief(a):
    p = Project()
    c = p.claim(a.claim)
    if a.json:
        emit(dict(status_data(p, [c])[0], statement=c.statement, brief=brief(p, c)))
        return 0
    text = brief(p, c)
    if a.output:
        _write(Path(a.output), text)
        out(f"Wrote {a.output}.")
    else:
        out(text)
        st = p.state(c)
        out(style("Next: ", "bold") + (f"cribrate sign {c.id}" if st["stage"] == "ready" else next_step(p)))


def cmd_sign(a):
    p = Project()
    if a.retract:
        p.retract(a.claim, a.by)
        out(f"Your signature on `{a.claim}` is withdrawn.")
        return 0
    rec = p.sign(a.claim, a.relation, a.minutes, a.note or "", a.by)
    w = p.who(rec)
    out(f"Signed: {a.claim}, by {w['name']} ({a.relation}, {w['how']}).")
    if w["how"] == "unsigned name":
        out(wrap("This is a typed name. Anyone who can write to the repository could have typed it. "
                 "`cribrate identity` shows how to sign with a key."))
    out(wrap("The signature stops applying when the statement, a checked file, a check or an answer changes."))
    footer(p)


def cmd_verify(a):
    p = Project(signers=Path(a.signers).resolve() if a.signers else None, strict=False)
    rows, problems, data = [], list(p.errors), []
    for c in p.claims.values():
        st = p.state(c)
        problems += [f"{c.id}: {x}" for x in st["problems"]]
        missing = [k for k, s in st["checks"].items() if s["status"] == "missing"]
        word = "UNVERIFIABLE" if missing else render.STATE[claim_word(st)][0]
        who = "; ".join(f"{person(s)}, {s['at'][:10]}" for s in st["signed"]) or "-"
        rows.append([c.id, word, who])
        problems += [f"{c.id}: check `{k}`: {st['checks'][k]['summary']}" for k in missing]
        problems += [f"{c.id}: the signature by {s['name']} no longer applies: {s['why']}" for s in st["lapsed"]]
        data.append(dict(id=c.id, state=word, signed=[dict(name=s["name"], how=s["how"], fingerprint=s["fingerprint"],
                                                           at=s["at"]) for s in st["signed"]]))
    if a.json:
        emit(dict(signers={fp: v for fp, v in (p.signers or {}).items()}, claims=data, problems=problems))
        return 1 if problems else 0
    out(wrap("Nothing was run. This compares the files here with what the records were made for, and "
             "checks every signature."))
    out()
    if p.signers is None:
        out(wrap("There is no signers file: every name in this record is typed, not signed. "
                 "Nothing shows who wrote an answer or a signature."))
    else:
        src = "the file you gave" if p.own_signers else f"{p.signers_file.relative_to(p.root).as_posix()}, which the repository's authors control"
        out(wrap(f"Keys taken as valid, from {src}. Confirm each fingerprint with its owner by another channel:"))
        for fp, v in p.signers.items():
            out(f"  {v['name']:20} {v['type']:12} {fp}")
    out()
    if rows:
        out(table(["CLAIM", "STATE", "SIGNED BY"], rows))
    for x in problems:
        out(wrap(x, 2))
    out()
    out(wrap("A passing state means a recorded result exists for exactly these files. To see the checks pass "
             "yourself, run them (`cribrate run --force`), in a container if you do not trust the repository."))
    return 1 if problems else 0


def cmd_check(a):
    p = Project(strict=False)
    bad = p.violations()
    waiting = len([q for q in p.inbox()])
    if a.json:
        emit(dict(ok=not bad, problems=bad, questions_waiting=waiting))
    else:
        for x in bad:
            out(wrap(x, 6, style("FAIL", "bad")))
        if not bad:
            out(f"ok: {len(p.claims)} claim{'s' * (len(p.claims) != 1)}; nothing fails, nothing is out of date, "
                "every public claim is signed" + (f"; {waiting} question{'s' * (waiting > 1)} waiting" if waiting else ""))
    return 1 if bad else 3 if a.strict and waiting else 0


def _secs(s: float) -> str:
    s = round(s)
    return f"{s} s" if s < 120 else f"{s / 60:.1f} min" if s < 5400 else f"{s / 3600:.1f} h"


def time_section(times: dict) -> list[str]:
    """The time section of the report, from `Project.time_report` (see docs/time.md)."""
    L = ["## Time", "",
         "As recorded, not estimated. Machine: the run time of the results each claim's state rests on.",
         "Checks settled by a machine needed no person; the others asked one or more questions. A",
         "person's seconds are measured by `cribrate next` while a question is on screen (`cribrate",
         "answer` records them only with `--seconds`); signing minutes are what the signer stated.", "",
         "| Claim | Machine | Checks: by machine / with a person / waiting / not settled "
         "| Questions: reached a person / open | Answers (readings) | Signing |",
         "|---|---|---|---|---|---|"]

    def row(name: str, t: dict) -> str:
        c, q, h, m = t["checks"], t["questions"], t["person"], t["machine"]
        untimed = h["answers_untimed"]
        return (f"| {name} | {_secs(m['seconds'])} | {c['settled_by_machine']} / {c['settled_with_a_person']} / "
                f"{c['waiting_for_a_person']} / {c['not_settled']} | {q['reached_a_person']} / {q['open']} | "
                f"{_secs(h['answer_seconds'])} ({_secs(h['reading_seconds'])})"
                + (f", {untimed} untimed" if untimed else "") + f" | {h['signing_minutes']} min |")

    L += [row(f"`{t['id']}`", t) for t in times["claims"]]
    if len(times["claims"]) > 1:
        L.append(row("**All claims**", times["total"]))
    by_type = times["total"].get("machine", {}).get("seconds_by_type") or {}
    if by_type:
        L += ["", "Machine time by check type: " + ", ".join(f"{k} {_secs(v)}" for k, v in by_type.items()) + "."]
    if times["total"].get("machine", {}).get("runs"):
        m = times["total"]["machine"]
        L.append(f"All {m['runs']} runs ever recorded, reruns included, took {_secs(m['seconds_all_runs'])}"
                 + (f", of which {m['errors']} ended in ERROR (could not be run) after {_secs(m['error_seconds'])}"
                    if m.get("errors") else "") + ".")
    L += ["", "The same numbers, for scripts: `cribrate report --json` (key `time`)."]
    return L


def cmd_report(a):
    p = Project()
    L = [f"# Verification record: {p.config.get('project', p.root.name)}", "",
         "Generated by `cribrate report`. For each claim: what it needs, how each need was",
         "established, and whether a named person has signed. A result or a signature counts",
         "only while the content it was given for is unchanged.", "",
         "| Claim | Kind | Established | Not established | Signed |", "|---|---|---|---|---|"]
    for c in p.claims.values():
        st = p.state(c)
        done = "; ".join(f"{ob}: {', '.join(e['how'])}" for ob, e in st["needs"].items() if e["done"]) or "nothing yet"
        open_ = ", ".join([ob for ob, e in st["needs"].items() if not e["done"]]
                          + [f"{ob} (skipped)" for ob in c.waived]) or "none"
        sig = "; ".join(f"{person(s)}, {s['at'][:10]}" for s in st["signed"]) or "no"
        L.append(f"| {c.title}{' (public)' if c.public else ''} | {c.kind} | {done} | {open_} | {sig} |")
    if p.signers is None:
        L += ["", "Names are typed, not signed: the project has no signers file."]
    audits = p.audits()
    L += ["", "## How often a full manual audit agreed with a signature", ""]
    if audits:
        k, n = sum(x["agree"] for x in audits), len(audits)
        lo = stats.lower_bound(k, n)
        L.append(f"{k} of {n} audited claims agreed (true agreement rate at least {lo:.0%} at 95% confidence).")
    else:
        L.append("No audits recorded yet. Until there are, the reliability of this record is unmeasured.")
    times = p.time_report()
    L += ["", *time_section(times)]
    if a.json:
        data = dict(project=p.config.get("project", p.root.name), signers_file=p.signers is not None,
                    claims=[dict(id=c.id, title=c.title, kind=c.kind, public=c.public, stage=p.state(c)["stage"],
                                 established={ob: e["how"] for ob, e in p.state(c)["needs"].items() if e["done"]},
                                 not_established=[ob for ob, e in p.state(c)["needs"].items() if not e["done"]],
                                 skipped=sorted(c.waived),
                                 signed=[dict(name=s["name"], how=s["how"], relation=s["relation"], at=s["at"],
                                              minutes=s["minutes"]) for s in p.state(c)["signed"]])
                            for c in p.claims.values()],
                    audits=dict(agreed=sum(x["agree"] for x in audits), audited=len(audits)), time=times)
        if a.output:
            _write(Path(a.output), json.dumps(data, indent=1, ensure_ascii=False) + "\n")
            out(f"Wrote {a.output}.")
        else:
            emit(data)
        return 0
    text = "\n".join(L) + "\n"
    if a.output:
        _write(Path(a.output), text)
        out(f"Wrote {a.output}.")
    else:
        out(text)


def cmd_audit(a):
    p = Project()
    if a.claim is None:
        done = {x["subject"] for x in p.audits()}
        pool = [c for c in p.claims.values() if p.stage(c) == "signed" and p.state(c)["digest"] not in done]
        if not pool:
            raise CribrateError("no signed claim is waiting for an audit")
        c = secrets.choice(pool)
        out(wrap(f"Audit `{c.id}` in full, by hand, without looking at the brief: {c.title}"))
        out(f"Then: cribrate audit {c.id} --agree     or     cribrate audit {c.id} --disagree --note \"what was wrong\"")
        return 0
    if a.agree == a.disagree:
        raise CribrateError("give exactly one of --agree and --disagree")
    r = p.add_audit(a.claim, a.agree, a.minutes, a.note or "", a.by)
    out(f"Audit recorded: {a.claim}, {'agrees' if r['body']['agree'] else 'DISAGREES'} with the signature.")


def cmd_scan(a):
    from .scan import ScanError, render_text, scan_report
    try:
        result = scan_report(a.report, a.against, all_numbers=a.all, exclude=a.exclude or ())
    except ScanError as e:
        print(wrap(f"cribrate scan: {e}"), file=sys.stderr)
        return 2
    if a.json:
        emit(result.to_dict())
        if result.index.skipped:
            print(f"cribrate scan: {len(result.index.skipped)} artifact path(s) were skipped; "
                  "run without --json to see why", file=sys.stderr)
    else:
        out(render_text(result, all_numbers=a.all))
    return result.exit_code


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    for stream in (sys.stdout, sys.stderr):
        # Windows consoles and redirected output default to a legacy code page;
        # cribrate prints names, quotations and symbols that need UTF-8.
        if hasattr(stream, "reconfigure") and (stream.encoding or "").lower() not in ("utf-8", "utf8"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    render.plain = "--plain" in argv
    argv = [x for x in argv if x != "--plain"]
    ap = argparse.ArgumentParser(prog="cribrate", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=f"cribrate {__version__}")
    ap.set_defaults(f=cmd_welcome, cmd=None)
    sub = ap.add_subparsers(dest="cmd", metavar="COMMAND")

    def cmd(name, f, **kw):
        s = sub.add_parser(name, **kw)
        s.set_defaults(f=f)
        return s

    cmd("init", cmd_init)
    s = cmd("new", cmd_new); s.add_argument("id", nargs="?"); s.add_argument("--kind", choices=list(REQUIRED))
    s.add_argument("--title")
    cmd("lint", cmd_lint)
    s = cmd("identity", cmd_identity); s.add_argument("--name"); s.add_argument("--key")
    s.add_argument("--enroll", action="store_true", help="add your key to this project's signers file")
    cmd("words", cmd_words)
    s = cmd("agents", cmd_agents); s.add_argument("--write", metavar="FILE", help="e.g. AGENTS.md or CLAUDE.md")
    s.add_argument("action", nargs="?", choices=["install", "print"],
                   help="install: connect assistants at user level (a dry run unless --yes); print: what to paste")
    s.add_argument("--for", dest="targets", metavar="NAMES", help="claude,codex,cursor,antigravity,gemini,copilot,generic")
    s.add_argument("--yes", action="store_true", help="write the files (install only)")
    s.add_argument("--launcher", choices=["auto", "uvx"], default="auto", help="how assistants start the server")
    cmd("mcp", cmd_mcp)
    s = cmd("run", cmd_run); s.add_argument("claim", nargs="?"); s.add_argument("--only", metavar="CHECK")
    s.add_argument("--force", action="store_true", help="run even what is up to date")
    s = cmd("status", cmd_status); s.add_argument("claim", nargs="?"); s.add_argument("--json", action="store_true")
    s = cmd("inbox", cmd_inbox); s.add_argument("question", nargs="?", metavar="CLAIM#N", help="show one question")
    s.add_argument("--all", action="store_true")
    s.add_argument("--minutes", type=float, help="fit the list into this much time")
    s.add_argument("--kind", action="append", choices=QUESTION_KIND_NAMES, metavar="KIND",
                   help="only questions of this kind (repeatable): " + ", ".join(QUESTION_KIND_NAMES))
    s.add_argument("--json", action="store_true")
    s = cmd("next", cmd_next)
    s.add_argument("--minutes", type=float, help="offer only questions that fit into this much time")
    s.add_argument("--kind", action="append", choices=QUESTION_KIND_NAMES, metavar="KIND",
                   help="only questions of this kind (repeatable), shortest first: " + ", ".join(QUESTION_KIND_NAMES))
    s = cmd("answer", cmd_answer); s.add_argument("question", metavar="CLAIM#N"); s.add_argument("word")
    s.add_argument("-m", "--reason"); s.add_argument("--by"); s.add_argument("--seconds", type=int)
    for name in ("accept", "reject"):
        s = cmd(name, cmd_gone); s.add_argument("rest", nargs="*"); s.add_argument("--note"); s.add_argument("--by")
    s = cmd("brief", cmd_brief); s.add_argument("claim"); s.add_argument("-o", "--output")
    s.add_argument("--json", action="store_true")
    s = cmd("sign", cmd_sign); s.add_argument("claim"); s.add_argument("--by")
    s.add_argument("--relation", default="author", help="author, co-author, outside reader, ...")
    s.add_argument("--minutes", type=int); s.add_argument("--note")
    s.add_argument("--retract", action="store_true", help="withdraw your signature")
    s = cmd("verify", cmd_verify); s.add_argument("--signers", metavar="FILE", help="your own list of trusted keys")
    s.add_argument("--json", action="store_true")
    s = cmd("check", cmd_check); s.add_argument("--strict", action="store_true"); s.add_argument("--json", action="store_true")
    s = cmd("report", cmd_report); s.add_argument("-o", "--output")
    s.add_argument("--json", action="store_true", help="the same record, with the time section, as JSON")
    s = cmd("audit", cmd_audit); s.add_argument("claim", nargs="?"); s.add_argument("--agree", action="store_true")
    s.add_argument("--disagree", action="store_true"); s.add_argument("--by"); s.add_argument("--minutes", type=int)
    s.add_argument("--note")
    s = cmd("scan", cmd_scan, description="Check a report's numbers against run outputs. No setup; writes nothing.")
    s.add_argument("report", help="a Markdown (.md) or LaTeX (.tex) report")
    s.add_argument("--against", action="append", required=True, metavar="DIR",
                   help="a directory (or file) of run outputs; repeat for several")
    s.add_argument("--exclude", action="append", metavar="GLOB",
                   help="leave out artifact paths matching GLOB, relative to each --against path "
                        "(case-sensitive; ** spans directories, e.g. '**/fplll-strategies'); repeat for several")
    s.add_argument("--all", action="store_true", help="also check years, counts, references and other context")
    s.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        return a.f(a) or 0
    except (CribrateError, signing.SigningError) as e:
        print(wrap(f"cribrate: {e}"), file=sys.stderr)
        return 2
    except (KeyboardInterrupt, EOFError):
        print("\nStopped.", file=sys.stderr)
        return 130
    except BrokenPipeError:
        return 0


if __name__ == "__main__":
    sys.exit(main())
