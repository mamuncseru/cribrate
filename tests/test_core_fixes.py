"""Regression tests for the review findings on the core (proc, model paths, canonical)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

from cribrate import proc

PY = sys.executable


# ------------------------------ proc.resolve on Windows ------------------------------

@pytest.fixture
def windows(monkeypatch):
    """proc as it behaves on Windows (the lookup is done by proc itself, so this is faithful)."""
    monkeypatch.setattr(proc, "WINDOWS", True)
    monkeypatch.setattr(sys, "platform", "win32")
    return monkeypatch


def _touch(p: Path) -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"")
    return p


def test_windows_never_runs_a_program_from_cribrates_own_working_directory(windows, tmp_path):
    planted = tmp_path / "project"
    _touch(planted / "git.BAT")
    real = _touch(tmp_path / "bin" / "git.EXE")
    windows.chdir(planted)
    env = {"PATH": str(real.parent), "PATHEXT": ".COM;.EXE;.BAT;.CMD"}
    assert proc.resolve("git", tmp_path / "elsewhere", env) == str(real)
    # Nothing on the child's PATH: not found, even though ./git.BAT exists.
    assert proc.resolve("git", planted, dict(env, PATH=str(tmp_path / "empty"))) is None


def test_windows_relative_path_entries_are_not_searched(windows, tmp_path):
    _touch(tmp_path / "git.CMD")
    windows.chdir(tmp_path)
    assert proc.resolve("git", tmp_path, {"PATH": ".;bin", "PATHEXT": ".EXE;.CMD"}) is None


def test_windows_path_and_pathext_are_matched_without_case(windows, tmp_path):
    exe = _touch(tmp_path / "bin" / "python.EXE")
    assert proc.resolve("python", tmp_path, {"Path": str(exe.parent), "PathExt": ".EXE"}) == str(exe)
    assert proc.resolve("python.EXE", tmp_path, {"Path": str(exe.parent), "PathExt": ".exe"}) == str(exe)


def test_windows_a_directory_part_gets_pathext_on_every_python(windows, tmp_path):
    exe = _touch(tmp_path / ".venv" / "Scripts" / "python.EXE")
    env = {"PATH": "", "PATHEXT": ".COM;.EXE;.BAT;.CMD"}
    assert proc.resolve(".venv/Scripts/python", tmp_path, env) == str(exe)
    assert proc.resolve(".venv/Scripts/absent", tmp_path, env) is None


def test_windows_taskkill_comes_from_the_system_folder(windows, tmp_path, monkeypatch):
    _touch(tmp_path / "taskkill.EXE")
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "Windows"
    tk = _touch(root / "System32" / "taskkill.exe")
    monkeypatch.setenv("SystemRoot", str(root))
    assert proc._taskkill() == str(tk)
    # Set both spellings rather than deleting one: on real Windows they are the same
    # variable, and deleting SYSTEMROOT would also remove SystemRoot.
    monkeypatch.setenv("SystemRoot", str(tmp_path / "nowhere"))
    monkeypatch.setenv("SYSTEMROOT", str(tmp_path / "nowhere"))
    assert proc._taskkill() is None


# ------------------------------ interrupts kill the tree ------------------------------

TREE = """
import subprocess, sys, time, pathlib
g = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
pathlib.Path(sys.argv[1]).write_text(f"{g.pid}", encoding="utf-8")
time.sleep(60)
"""


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    # A zombie still answers kill(0); look at its state.
    try:
        state = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8").rsplit(")", 1)[1].split()[0]
        return state not in ("Z", "X", "x")       # zombie or dying: the process has ended
    except FileNotFoundError:
        return False                              # reaped between kill(0) and this read
    except OSError:
        return True


@pytest.mark.skipif(os.name == "nt", reason="the POSIX process-group path")
def test_an_interrupt_while_waiting_kills_the_whole_tree(tmp_path, monkeypatch):
    marker = tmp_path / "grandchild.pid"
    (tmp_path / "tree.py").write_text(TREE, encoding="utf-8")
    real = subprocess.Popen.communicate
    seen = {}

    def interrupted(self, *a, **k):
        seen["pid"] = self.pid
        deadline = time.monotonic() + 30
        while not (marker.exists() and marker.read_text(encoding="utf-8")) and time.monotonic() < deadline:
            time.sleep(0.05)
        raise KeyboardInterrupt

    monkeypatch.setattr(subprocess.Popen, "communicate", interrupted)
    with pytest.raises(KeyboardInterrupt):
        proc.run([PY, "tree.py", str(marker)], cwd=tmp_path, timeout=120)
    monkeypatch.setattr(subprocess.Popen, "communicate", real)
    grandchild = int(marker.read_text(encoding="utf-8"))
    deadline = time.monotonic() + 10
    while True:
        child_alive, grandchild_alive = _alive(seen["pid"]), _alive(grandchild)
        if not (child_alive or grandchild_alive) or time.monotonic() > deadline:
            break
        time.sleep(0.1)
    assert not child_alive, "the direct child survived the interrupt"
    assert not grandchild_alive, "the grandchild survived the interrupt"


# ------------------------------ subjects across checkouts ------------------------------

from cribrate import canonical  # noqa: E402
from cribrate.model import CribrateError, Project  # noqa: E402

DEMO = Path(__file__).resolve().parents[1] / "examples" / "demo"
# Project.subject() of each demo check, computed on Linux (core.autocrlf false) from the committed
# files.  The Windows CI job with core.autocrlf=true runs this test on its own checkout (design 4.6).
DEMO_SUBJECTS = {
    "tests": "f6da0a8361bf01387a64d1bc84bb05d5fe5e83a885595cc3922c49cc174c8a83",
    "number": "5add4a8bb5f3e153c83d9540c5fbae3968f93a0cf92ebab53f5bd68a54c87491",   # values behaviour 2 (checks.BEHAVIOUR)
    "second-implementation": "0c59258acfd12308fb9a77aad16cad504a828d32873baebb077ad0b58c2c3134",
}


def _demo_copy(dest: Path) -> Path:
    shutil.copytree(DEMO, dest, ignore=shutil.ignore_patterns("__pycache__", ".cribrate", ".pytest_cache"))
    return dest


def _subjects(root: Path) -> dict[str, str]:
    p = Project(root)
    c = p.claim("prime-count")
    return {chk["id"]: p.subject(c, chk) for chk in c.checks}


def _crlf(root: Path, suffixes=(".py", ".md", ".yml")) -> None:
    for f in root.rglob("*"):
        if f.is_file() and f.suffix in suffixes:
            f.write_bytes(f.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))


def test_subjects_do_not_depend_on_line_endings_of_text_files(tmp_path):
    root = _demo_copy(tmp_path / "demo")
    before = _subjects(root)
    _crlf(root)
    assert _subjects(root) == before


def test_demo_subjects_match_the_values_committed_from_linux(tmp_path):
    got = _subjects(_demo_copy(tmp_path / "demo"))
    assert got == DEMO_SUBJECTS


def test_results_written_with_raw_digests_still_count(tmp_path):
    root = _demo_copy(tmp_path / "demo")
    p = Project(root)
    c = p.claim("prime-count")
    for chk in c.checks:                               # results as v0.2a wrote them: raw-byte subjects
        p.add_result(c, chk, p.subject(c, chk, legacy=True), dict(status="pass", summary="ok"), 1.0)
    p = Project(root)
    st = p.state(p.claim("prime-count"))
    assert all(s["status"] == "pass" for s in st["checks"].values())
    assert not any(s["env_changed"] for s in st["checks"].values())
    # The check keeps the subject its result is about, so the claim digest a signature covers is unchanged.
    assert {i: s["subject"] for i, s in st["checks"].items()} == {
        chk["id"]: p.subject(p.claim("prime-count"), chk, legacy=True) for chk in p.claim("prime-count").checks}
    digest = st["digest"]
    # The same bytes: the old results still apply.  Different bytes: they lapse, as before.
    (root / "code" / "reference.py").write_text("# changed\n", encoding="utf-8")
    p = Project(root)
    st = p.state(p.claim("prime-count"))
    assert st["checks"]["second-implementation"]["status"] == "out of date"
    assert st["digest"] != digest


# ------------------------------ which files a pattern selects ------------------------------

def _project(root: Path, files: dict[str, str], patterns: str = "[code/x.py]") -> Project:
    (root / "cribrate" / "claims").mkdir(parents=True)
    (root / "cribrate.yml").write_text("project: t\n", encoding="utf-8")
    (root / "cribrate" / "claims" / "c.yml").write_text(
        "id: c\ntitle: T\nkind: theorem-prose\nstatement: S.\n"
        f"checks: [{{id: k, type: reading, establishes: derivation, files: {patterns}}}]\n", encoding="utf-8")
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    return Project(root)


def test_patterns_are_case_sensitive_on_every_platform(tmp_path):
    p = _project(tmp_path, {"code/count.py": "1", "code/ref.py": "2", "code/.hidden.py": "3"})
    assert p.files(["code/*.PY?"]) == []
    with pytest.raises(FileNotFoundError):
        p.files(["Code/count.py"])                     # macOS and Windows would find code/count.py
    rel = [f.relative_to(tmp_path).as_posix() for f in p.files(["code/*.py"])]
    assert rel == ["code/count.py", "code/ref.py"]     # sorted; dot-names need a dot in the pattern
    assert [f.name for f in p.files(["code/.*.py"])] == [".hidden.py"]
    assert [f.relative_to(tmp_path).as_posix() for f in p.files(["**/ref.py"])] == ["code/ref.py"]


def test_patterns_do_not_follow_the_platforms_case_folding(tmp_path, monkeypatch):
    # fnmatch (under glob) folds case when os.path is ntpath, as on Windows.
    import fnmatch
    import ntpath
    import types
    monkeypatch.setattr(fnmatch, "os", types.SimpleNamespace(path=ntpath))
    p = _project(tmp_path, {"code/count.py": "1"})
    assert p.files(["code/*.PY?"]) == []


@pytest.mark.skipif(sys.platform in ("win32", "darwin"), reason="needs a case-sensitive file system")
def test_a_pattern_matching_paths_that_differ_only_in_case_is_refused(tmp_path):
    p = _project(tmp_path, {"code/a.py": "1", "code/A.py": "2"})
    with pytest.raises(CribrateError, match="one file on Windows and macOS"):
        p.files(["code/*.py"])
    assert any("differ only in case" in e for e in p.path_problems())


def test_lint_reports_names_windows_cannot_create(tmp_path, monkeypatch, capsys):
    from cribrate.cli import main
    monkeypatch.setattr("cribrate.cli.REGISTRY", tmp_path / "registry")
    p = _project(tmp_path / "proj", {"code/x.py": "1", "data/aux.csv": "2"})
    assert any("aux.csv" in e and "reserved" in e for e in p.path_problems())
    monkeypatch.chdir(tmp_path / "proj")
    assert main(["lint"]) == 2
    assert "data/aux.csv" in capsys.readouterr().out


@pytest.mark.parametrize("bad", ["/Users/me/results.csv", "D:results.csv", "C:/x.py", "code\\x.py", "../x.py",
                                 "code/../../x.py"])
def test_paths_that_leave_the_project_are_refused_on_every_platform(tmp_path, bad):
    p = _project(tmp_path, {"code/x.py": "1"})
    with pytest.raises(CribrateError, match="leaves the project"):
        p.files([bad])


@pytest.mark.parametrize("bad", ["D:results.csv", "/tmp/results.csv", "..\\x"])
def test_rerun_refuses_produces_outside_the_scratch_copy(tmp_path, bad):
    from cribrate.checks import deterministic
    p = _project(tmp_path, {"code/x.py": "1"})
    with pytest.raises(CribrateError, match="leaves the project"):
        deterministic.rerun(p, p.claim("c"), {"run": [PY, "-c", "pass"], "produces": [bad]})


# ------------------------------ canonical ------------------------------

def test_loads_maps_overlong_integers_to_integer_range():
    with pytest.raises(canonical.CanonicalError) as e:
        canonical.loads("1" + "0" * 5000)
    assert e.value.code == "integer-range"
    with pytest.raises(canonical.CanonicalError) as e:
        canonical.loads("[9007199254740992]")
    assert e.value.code == "integer-range"
    assert canonical.loads("[-9007199254740991]") == [-9007199254740991]


def test_tree_digest_refuses_two_spellings_of_one_path():
    d = str(canonical.artifact_digest("x.py", b"x"))
    for a, b in [("caf\u00e9.py", "cafe\u0301.py"), ("a/b.py", "a//b.py"), ("./5", "5")]:
        with pytest.raises(canonical.CanonicalError) as e:
            canonical.tree_digest({a: d, b: d})
        assert e.value.code == "duplicate-key"


@pytest.mark.parametrize("name", ["data/COM\u00b9.txt", "LPT\u00b3", "CONIN$", "conout$.log"])
def test_more_windows_device_names(name):
    assert canonical.windows_problems(name)
