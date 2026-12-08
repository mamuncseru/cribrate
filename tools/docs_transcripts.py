"""Generate the command transcripts that the documentation site shows.

Every terminal output on the site is produced by this script from the real
CLI and written to ``docs/_transcripts/NAME.txt``; the pages include those
files with ``pymdownx.snippets``.  Nothing printed on the site is typed by
hand, so an output that changes shows up as a diff, and CI fails until the
transcripts are regenerated.

    python tools/docs_transcripts.py            # regenerate docs/_transcripts/
    python tools/docs_transcripts.py --check    # exit 1 if a transcript drifted
    python tools/docs_transcripts.py --only demo,scan-demo
    python tools/docs_transcripts.py --snapshots  # also the Lean and network sessions

How a session runs:

* Its source folder (``examples/demo``, a fixture under ``docs/_fixtures``,
  or nothing) is copied to a fresh temporary folder; the repository is never
  written to except ``docs/_transcripts/``.
* cribrate is this checkout's (``src/`` first on ``PYTHONPATH``), run with
  ``--plain``, ``COLUMNS=88``, ``TZ=UTC`` and a temporary home folder, so
  the output does not depend on the terminal, the time zone or the
  configuration of the machine.
* Steps run in order: cribrate commands (captured or not), file edits, and
  git commits with fixed authors and dates.  Each captured command must exit
  with the status the manifest expects.
* Paths that would differ between machines (the temporary folder, the home
  folder, the Python environment) are replaced by fixed placeholders.

Snapshot sessions need tools CI does not have (Lean, network access to
arXiv).  They run only with ``--snapshots``; ``--check`` leaves their files
alone.  The ``--help`` transcripts depend on the Python minor version
(argparse changed its layout in 3.13), so they are checked only on the
version that wrote them (``HELP_PYTHON``).
"""

from __future__ import annotations

import argparse
import difflib
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "_transcripts"
FIXTURES = "docs/_fixtures"
HELP_PYTHON = (3, 11)
BOOT = "import sys; from cribrate.cli import main; sys.exit(main())"
GIT_DATE = "2026-11-02T09:{:02d}:00+00:00"


# ------------------------------- the manifest -------------------------------

@dataclass
class Cmd:
    """Run `cribrate ARGS`; with `name`, write its output to NAME.txt."""
    name: str | None
    args: list[str]
    expect: int = 0
    shown: str | None = None            # the command as printed, when it differs from `args`


@dataclass
class Edit:
    """Replace `old` (which must occur) by `new` in a file of the session."""
    path: str
    old: str
    new: str


@dataclass
class Write:
    path: str
    text: str


@dataclass
class Copy:
    """Copy a file within the session (to add a file the story adds later)."""
    src: str
    dst: str


@dataclass
class Python:
    """Run `python ARGS` in the session, as the project's own scripts are run; output not kept."""
    args: list[str]


@dataclass
class Commit:
    """`git add PATHS` and commit, with a fixed author and date."""
    paths: list[str]
    message: str


@dataclass
class Py:
    """Run a Python snippet that imports cribrate; write what it prints to NAME.txt."""
    name: str
    code: str


@dataclass
class Session:
    name: str
    source: str | None                  # a folder of this repository, copied first
    steps: list
    snapshot: bool = False              # needs Lean or the network: only with --snapshots
    help_text: bool = False             # argparse output: checked only on HELP_PYTHON
    git: bool = False                   # initialise a git repository first
    needs: list[str] = field(default_factory=list)   # programs that must be on PATH


HELP_COMMANDS = ["status", "run", "next", "brief", "sign", "scan", "init", "new", "lint", "identity",
                 "agents", "words", "inbox", "answer", "verify", "check", "report", "audit", "mcp"]

MCP_TOOLS = """\
import json
from cribrate.mcp_server import tool_list
for t in tool_list():
    print(f"## `{t['name']}`")
    print()
    print(f"**{t['title']}.** {t['description']}")
    print()
    print("```json")
    print(json.dumps(t["inputSchema"], indent=1))
    print("```")
    print()
"""

MCP_QUESTIONS = """\
import json
from pathlib import Path
from cribrate.mcp_server import call_tool
print(json.dumps(call_tool("list_questions", {"project": str(Path.cwd())}), indent=1, ensure_ascii=False))
"""

ERROR_CODES = """\
from cribrate.protocol import CODES
for code, meaning in CODES.items():
    print(f"{code:22} {meaning}")
"""

SESSIONS = [
    Session("help", None, help_text=True, steps=[
        Cmd("help", ["--help"]),
        *[Cmd(f"help-{c}", [c, "--help"]) for c in HELP_COMMANDS],
    ]),
    Session("words", None, steps=[Cmd("words", ["words"])]),
    Session("protocol", None, steps=[Py("mcp-tools", MCP_TOOLS), Py("error-codes", ERROR_CODES)]),

    # Get started: scan with no setup.
    Session("scan-demo", "examples/scan-demo", steps=[
        Cmd("scan-demo", ["scan", "mixup-ablation.md", "--against", "runs/"], expect=1),
        Cmd("scan-demo-all", ["scan", "mixup-ablation.md", "--against", "runs/", "--all"], expect=1),
        Cmd("scan-demo-json", ["scan", "mixup-ablation.md", "--against", "runs/", "--json"], expect=1),
    ]),
    # Get started: the claim workflow, up to the point where a person decides.
    Session("demo", "examples/demo", steps=[
        Cmd("demo-status-before", []),
        Cmd("demo-lint", ["lint"]),
        Cmd("demo-run", ["run"]),
        Cmd("demo-status", ["status"]),
        Cmd("demo-status-claim", ["status", "prime-count"]),
        Cmd("demo-inbox", ["inbox"]),
        Cmd("demo-question", ["inbox", "prime-count#1"]),
        Cmd("demo-brief", ["brief", "prime-count"]),
        Cmd("demo-check", ["check"], expect=1),
        Cmd("demo-verify", ["verify"]),
        Cmd("demo-run-again", ["run"]),
        Py("mcp-questions", MCP_QUESTIONS),
    ]),
    # Guides: how command, values and differential fail.
    Session("demo-fail", "examples/demo", steps=[
        Edit("code/count_primes.py", "int(n**0.5) + 1", "int(n**0.5)"),
        Cmd("command-fail", ["run", "--only", "tests"], expect=1),
        Cmd("command-fail-status", ["status", "prime-count"]),
    ]),
    Session("values-fail", "examples/demo", steps=[
        Edit("cribrate/claims/prime-count.yml", '{text: "78,498"', '{text: "78,499"'),
        Cmd("values-fail", ["run", "--only", "number"], expect=1),
    ]),
    Session("differential-vacuous", "examples/demo", steps=[
        Edit("cribrate/claims/prime-count.yml", "inputs: [0, 2, 3, 4, 10, 100, 121, 122, 1000, 30000]",
             "inputs: [0, 1, 2]"),
        Cmd("differential-vacuous", ["run", "--only", "second-implementation"], expect=1),
    ]),
    # Setting up a project from nothing.
    Session("init", None, steps=[
        Cmd("init", ["init"]),
        Cmd("new", ["new", "my-result", "--kind", "empirical", "--title", "Mixup beats CutMix"]),
        Cmd("new-lint", ["lint"], expect=2),
    ]),
    # Assistants.
    Session("agents", None, steps=[
        Cmd("agents-section", ["agents"]),
        Cmd("agents-print-cursor", ["agents", "print", "--for", "cursor"]),
        Cmd("agents-install-dry", ["agents", "install", "--for", "claude,codex"]),
    ]),
    Session("mcp-demo", "examples/scan-demo", steps=[Py("mcp-scan", """\
import json
from pathlib import Path
from cribrate.mcp_server import call_tool
reply = call_tool("scan_report", {"project": str(Path.cwd()), "report": "mixup-ablation.md", "against": ["runs"]})
data = reply["data"]
print(json.dumps({"ok": reply["ok"], "kind": reply["kind"], "counts": data["counts"], "next": reply["next"]},
                 indent=1))
""")]),

    # Scan: a report that quotes means, against per-instance data, then against a summary.
    Session("summary", f"{FIXTURES}/summary", steps=[
        Cmd("summary-before", ["scan", "attack-scan.md", "--against", "runs/"], expect=1),
        Python(["code/summarize.py"]),
        Cmd("summary-after", ["scan", "attack-scan.md", "--against", "results/"]),
        Copy("later/attack-means.yml", "cribrate/claims/attack-means.yml"),
        Cmd("summary-guard", ["run"]),
    ]),

    # Guides: one fixture per check type.
    Session("rerun", f"{FIXTURES}/rerun", steps=[
        Cmd("rerun-run", ["run"]),
        Cmd("rerun-status", ["status", "pi-estimate"]),
        Edit("data/results.csv", "100000,3.1540", "100000,3.1541"),
        Cmd("rerun-fail", ["run"], expect=1),
    ]),
    Session("rule", f"{FIXTURES}/rule", steps=[
        Cmd("rule-run", ["run"]),
        Edit("data/attack.csv", "100,0.75,0.64", "100,0.75,0.76"),
        Cmd("rule-fail", ["run"], expect=1),
        Edit("data/attack.csv", "100,0.75,0.76", "100,0.75,0.64"),
        Edit("cribrate/claims/survives-attack.yml",
             """      - {name: KILL, when: "any(r['attack'] >= r['baseline'] for r in runs)"}
      - {name: WEAKER, when: "max(r['attack'] / r['baseline'] for r in runs) > 0.97"}
""",
             """      - {name: KILL, when: "len(runs) > 100"}
"""),
        Cmd("rule-vacuous", ["run"], expect=1),
    ]),
    Session("order", f"{FIXTURES}/order", git=True, needs=["git"], steps=[
        Write(".gitignore", ".cribrate/\n"),
        Commit([".gitignore", "cribrate.yml", "cribrate/claims/registered.yml", "notes/registration.md",
                "code/experiment.py"], "Register the kill rule"),
        Commit(["data/results.csv"], "Results of the five runs"),
        Cmd("order-run", ["run"]),
        Edit("notes/registration.md", "KILL if the attack's\npayoff reaches", "KILL if the attack's\npayoff exceeds"),
        Commit(["notes/registration.md"], "Wording"),
        Cmd("order-fail", ["run"], expect=1),
    ]),
    Session("quote", f"{FIXTURES}/quote", steps=[
        Cmd("quote-run", ["run"]),
        Edit("cribrate/claims/notebook-says.yml", '"it disappears entirely at the smallest model size"',
             '"it vanishes at the smallest model size"'),
        Cmd("quote-fail", ["run"], expect=1),
        Edit("cribrate/claims/notebook-says.yml", '"it vanishes at the smallest model size"', '"disappears entirely"'),
        Cmd("quote-vacuous", ["run"], expect=1),
    ]),
    Session("reading", f"{FIXTURES}/reading", steps=[
        Cmd("reading-run", ["run"]),
        Cmd("reading-question", ["inbox", "odd-sum#1"]),
        Cmd("reading-brief", ["brief", "odd-sum"]),
    ]),
    Session("lean", f"{FIXTURES}/lean", snapshot=True, needs=["lake"], steps=[
        Cmd("lean-run", ["run"]),
        Cmd("lean-status", ["status", "odd-sum-formal"]),
        Cmd("lean-brief", ["brief", "odd-sum-formal"]),
        Edit("formal/Tiny/Main.lean", "      omega\n", "      sorry\n"),
        Cmd("lean-fail", ["run"], expect=1),
    ]),
    Session("citation", f"{FIXTURES}/citation", snapshot=True, steps=[
        Cmd("citation-run", ["run"]),
        Cmd("citation-question", ["inbox", "dqi-source#1"]),
        Edit("cribrate/claims/dqi-source.yml", '"uses the quantum Fourier transform to reduce',
             '"uses the quantum Fourier transform to quickly reduce'),
        Cmd("citation-missing", ["run"]),
        Cmd("citation-missing-question", ["inbox", "dqi-source#1"]),
    ]),
]


# --------------------------------- running ----------------------------------

class TranscriptError(Exception):
    pass


def _env(tmp: Path, extra_path: list[str]) -> dict:
    env = {k: v for k, v in os.environ.items()
           if k not in ("PYTHONPATH", "CRIBRATE_PROJECT", "CODEX_HOME", "NO_COLOR", "TERM", "COLUMNS", "LINES")}
    home = tmp / "home"
    home.mkdir(exist_ok=True)
    real_home = Path.home()
    if (real_home / ".elan").is_dir() and "ELAN_HOME" not in env:
        env["ELAN_HOME"] = str(real_home / ".elan")
        extra_path = [*extra_path, str(real_home / ".elan" / "bin")]
    env.update({
        "HOME": str(home), "USERPROFILE": str(home), "CRIBRATE_HOME": str(home / ".config" / "cribrate"),
        "PYTHONPATH": str(ROOT / "src"), "PYTHONIOENCODING": "utf-8", "PYTHONHASHSEED": "0",
        "PYTHONDONTWRITEBYTECODE": "1", "COLUMNS": "88", "LINES": "24", "TZ": "UTC", "NO_COLOR": "1",
        "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
        "PATH": os.pathsep.join([str(Path(sys.executable).parent), *extra_path, os.environ.get("PATH", "")]),
    })
    return env


def _placeholders(project: Path, home: Path) -> list[tuple[str, str]]:
    """Machine-specific strings and what the transcripts show instead, longest first."""
    pairs = [(str(project), "/path/to/project"), (str(home), "~"),
             (str(Path(sys.executable).parent), "/path/to/venv/bin"), (sys.executable, "/path/to/venv/bin/python")]
    for real in (project.resolve(), home.resolve()):
        pairs.append((str(real), "/path/to/project" if real == project.resolve() else "~"))
    pairs += [(a.replace("\\", "/"), b) for a, b in pairs if "\\" in a]
    return sorted(set(pairs), key=lambda p: -len(p[0]))


def _clean(text: str, pairs) -> str:
    for a, b in pairs:
        text = text.replace(a, b)
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").split("\n")]
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines) + "\n"


def _git(project: Path, env: dict, *args: str, n: int = 0) -> None:
    stamp = GIT_DATE.format(n)
    genv = dict(env, GIT_AUTHOR_NAME="Guide Author", GIT_AUTHOR_EMAIL="author@example.org",
                GIT_COMMITTER_NAME="Guide Author", GIT_COMMITTER_EMAIL="author@example.org",
                GIT_AUTHOR_DATE=stamp, GIT_COMMITTER_DATE=stamp)
    r = subprocess.run(["git", "-c", "init.defaultBranch=main", "-c", "core.autocrlf=false", *args],
                       cwd=project, env=genv, capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        raise TranscriptError(f"git {' '.join(args)} failed: {r.stderr.strip()}")


def run_session(s: Session, out: Path) -> list[str]:
    """Run one session; write its transcripts into `out`; return the names written."""
    missing = [p for p in s.needs if not shutil.which(p, path=_env(Path(tempfile.gettempdir()), [])["PATH"])]
    if missing:
        raise TranscriptError(f"session {s.name} needs {', '.join(missing)} on PATH")
    written = []
    with tempfile.TemporaryDirectory(prefix="cribrate-docs-") as t:
        tmp = Path(t)
        project = tmp / "project"
        if s.source:
            shutil.copytree(ROOT / s.source, project, ignore=shutil.ignore_patterns(".cribrate", "__pycache__", ".lake"))
        else:
            project.mkdir()
        env = _env(tmp, [])
        pairs = _placeholders(project, tmp / "home")
        commits = 0
        if s.git:
            _git(project, env, "init", "-q")
        for step in s.steps:
            if isinstance(step, Edit):
                f = project / step.path
                text = f.read_text(encoding="utf-8")
                if step.old not in text:
                    raise TranscriptError(f"session {s.name}: {step.path} does not contain {step.old!r}")
                f.write_bytes(text.replace(step.old, step.new).encode("utf-8"))
            elif isinstance(step, Write):
                (project / step.path).parent.mkdir(parents=True, exist_ok=True)
                (project / step.path).write_bytes(step.text.encode("utf-8"))
            elif isinstance(step, Copy):
                (project / step.dst).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(project / step.src, project / step.dst)
            elif isinstance(step, Python):
                r = subprocess.run([sys.executable, *step.args], cwd=project, env=env, capture_output=True,
                                   text=True, encoding="utf-8", timeout=600)
                if r.returncode != 0:
                    raise TranscriptError(f"session {s.name}: `python {' '.join(step.args)}` failed:\n{r.stderr}")
            elif isinstance(step, Commit):
                _git(project, env, "add", "--", *step.paths)
                _git(project, env, "commit", "-q", "-m", step.message, n=commits)
                commits += 1
            elif isinstance(step, Py):
                r = subprocess.run([sys.executable, "-c", step.code], cwd=project, env=env, capture_output=True,
                                   text=True, encoding="utf-8", timeout=600)
                if r.returncode != 0:
                    raise TranscriptError(f"session {s.name}, {step.name}: the snippet failed:\n{r.stderr}")
                (out / f"{step.name}.txt").write_bytes(_clean(r.stdout, pairs).encode("utf-8"))
                written.append(step.name)
            elif isinstance(step, Cmd):
                r = subprocess.run([sys.executable, "-c", BOOT, "--plain", *step.args], cwd=project, env=env,
                                   capture_output=True, text=True, encoding="utf-8", timeout=3600,
                                   stdin=subprocess.DEVNULL)
                if r.returncode != step.expect:
                    raise TranscriptError(f"session {s.name}: `cribrate {' '.join(step.args)}` exited {r.returncode}, "
                                          f"expected {step.expect}\n{r.stdout}\n{r.stderr}")
                if step.name:
                    shown = step.shown or " ".join(["cribrate", *[_quote(a) for a in step.args]])
                    body = r.stdout + (("\n" + r.stderr) if r.stderr.strip() else "")
                    (out / f"{step.name}.txt").write_bytes(_clean(f"$ {shown}\n{body}", pairs).encode("utf-8"))
                    written.append(step.name)
            else:
                raise TranscriptError(f"unknown step {step!r}")
    return written


def _quote(arg: str) -> str:
    return f'"{arg}"' if any(c in arg for c in " #*?") else arg


# ---------------------------------- main ------------------------------------

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="regenerate in a temporary folder and compare")
    ap.add_argument("--only", metavar="NAMES", help="comma-separated session names")
    ap.add_argument("--snapshots", action="store_true", help="also run the sessions that need Lean or the network")
    a = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    chosen = SESSIONS
    if a.only:
        names = set(a.only.split(","))
        unknown = names - {s.name for s in SESSIONS}
        if unknown:
            print(f"unknown session(s): {', '.join(sorted(unknown))}", file=sys.stderr)
            return 2
        chosen = [s for s in SESSIONS if s.name in names]
    elif not a.snapshots:
        chosen = [s for s in SESSIONS if not s.snapshot]
    on_help_python = sys.version_info[:2] == HELP_PYTHON
    if a.check and not on_help_python:
        skipped = [s.name for s in chosen if s.help_text]
        chosen = [s for s in chosen if not s.help_text]
        if skipped:
            print(f"note: not checking {', '.join(skipped)}: argparse layout differs from Python "
                  f"{HELP_PYTHON[0]}.{HELP_PYTHON[1]}, which wrote them")

    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="cribrate-transcripts-") as t:
        target = Path(t) if a.check else OUT
        made = []
        try:
            for s in chosen:
                made += run_session(s, target)
                print(f"{s.name}: done")
        except TranscriptError as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
        if not a.check:
            print(f"Wrote {len(made)} transcript(s) to {OUT.relative_to(ROOT).as_posix()}/.")
            return 0
        drift = []
        for name in made:
            new = (target / f"{name}.txt").read_text(encoding="utf-8")
            old_path = OUT / f"{name}.txt"
            old = old_path.read_text(encoding="utf-8") if old_path.exists() else ""
            if new != old:
                drift.append(name)
                sys.stdout.writelines(difflib.unified_diff(old.splitlines(True), new.splitlines(True),
                                                           f"committed/{name}.txt", f"regenerated/{name}.txt"))
        known = {st.name for s in SESSIONS for st in s.steps if isinstance(st, (Cmd, Py)) and st.name}
        stale = sorted(p.stem for p in OUT.glob("*.txt") if p.stem not in known)
        for name in stale:
            print(f"docs/_transcripts/{name}.txt is not produced by any session; delete it")
        if drift or stale:
            print(f"\n{len(drift)} transcript(s) drifted. Regenerate: python tools/docs_transcripts.py",
                  file=sys.stderr)
            return 1
        print(f"All {len(made)} checked transcript(s) match.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
