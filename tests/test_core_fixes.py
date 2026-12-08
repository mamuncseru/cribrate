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
    monkeypatch.setenv("SystemRoot", str(tmp_path / "nowhere"))
    monkeypatch.delenv("SYSTEMROOT", raising=False)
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
        return state != "Z"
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
    while (_alive(seen["pid"]) or _alive(grandchild)) and time.monotonic() < deadline:
        time.sleep(0.1)
    assert not _alive(seen["pid"]), "the direct child survived the interrupt"
    assert not _alive(grandchild), "the grandchild survived the interrupt"
