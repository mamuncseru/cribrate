"""Cross-platform behaviour: child processes, environments, encodings, paths.

Most tests run everywhere.  Windows-only behaviour is tested here through
the module flags (`proc.WINDOWS`, `store.WINDOWS`) and for real on the
windows-latest CI runners.
"""

import ast
import os
import shutil
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

from cribrate import proc
from cribrate.checks import deterministic
from cribrate.model import CribrateError, Project

PY = sys.executable
SRC = Path(__file__).resolve().parents[1] / "src" / "cribrate"


# ------------------------------- argv building -------------------------------

def test_a_list_is_run_as_it_stands():
    assert proc.command_argv(["python", "a b.py", 3]).argv == ["python", "a b.py", "3"]


def test_a_string_without_shell_keeps_the_0_1_bash_behaviour():
    assert proc.command_argv("make test").argv == ["bash", "-c", "make test"]
    assert proc.command_argv("make test", setup="source env.sh").argv == ["bash", "-c", "source env.sh\nmake test"]


def test_explicit_shells():
    assert proc.command_argv("ls", shell="sh").argv == ["sh", "-c", "ls"]
    assert proc.command_argv("ls", shell="bash", setup="x=1").argv == ["bash", "-c", "x=1\nls"]
    assert proc.command_argv("Get-Item .", shell="pwsh").argv[0] == "pwsh"
    assert proc.command_argv("Get-Item .", shell="pwsh").argv[-1] == "Get-Item ."


def test_cmd_shell_passes_the_script_verbatim_on_windows(monkeypatch):
    monkeypatch.setattr(proc, "WINDOWS", True)
    monkeypatch.setenv("COMSPEC", r"C:\Windows\system32\cmd.exe")
    c = proc.command_argv('echo "a & b"', shell="cmd")
    assert c.cmdline == r'"C:\Windows\system32\cmd.exe" /d /s /c "echo "a & b""'
    monkeypatch.setattr(proc, "WINDOWS", False)
    with pytest.raises(proc.ProcError, match="only available on Windows"):
        proc.command_argv("dir", shell="cmd")


def test_launcher_is_an_argv_prefix():
    assert proc.command_argv(["python", "t.py"], launcher=["uv", "run"]).argv == ["uv", "run", "python", "t.py"]
    assert proc.command_argv("make", launcher=["pixi", "run"]).argv == ["pixi", "run", "bash", "-c", "make"]


@pytest.mark.parametrize("kwargs,match", [
    (dict(run=["a"], shell="bash"), "only when `run:` is a string"),
    (dict(run=["a"], setup="source x"), "launcher"),
    (dict(run="a", shell="pwsh", setup="source x"), "launcher"),
    (dict(run="a", shell="zsh"), "not supported"),
    (dict(run=[]), "non-empty"),
    (dict(run=["a", None]), "list of strings"),
    (dict(run="  "), "command line"),
])
def test_commands_that_cannot_run_as_written_are_usage_errors(kwargs, match):
    with pytest.raises(proc.ProcError, match=match):
        proc.command_argv(**kwargs)


def test_substitute_replaces_in_strings_and_in_each_list_element():
    assert proc.substitute("f {input}", {"input": "3"}) == "f 3"
    assert proc.substitute(["f", "--n={input}", "{input}"], {"input": "a b"}) == ["f", "--n=a b", "a b"]


def test_describe_quotes_only_what_needs_it():
    assert proc.describe(["python", "a b.py", "x"]) == "python 'a b.py' x"
    assert proc.describe("make test") == "make test"


def test_batch_files_refuse_arguments_cmd_would_reinterpret(monkeypatch):
    monkeypatch.setattr(proc, "WINDOWS", True)
    proc._batch_ok(r"C:\env\conda.bat", ["run", "-n", "x"])
    with pytest.raises(proc.ProcError, match="batch file"):
        proc._batch_ok(r"C:\env\conda.BAT", ["run", "a & calc"])
    monkeypatch.setattr(proc, "WINDOWS", False)
    proc._batch_ok("/x/y.bat", ["a & b"])                # not Windows: nothing to reinterpret


# ------------------------------- running -------------------------------

def test_run_decodes_utf8_and_normalises_newlines(tmp_path):
    code = "import sys; sys.stdout.buffer.write('Gr\\u00fc\\u00df \\u4e16\\u754c\\r\\nzwei\\n'.encode('utf-8'))"
    r = proc.run([PY, "-c", code], cwd=tmp_path, timeout=60)
    assert r.returncode == 0 and r.stdout == "Gr\u00fc\u00df \u4e16\u754c\nzwei\n" and not r.timed_out


def test_child_pythons_print_non_ascii_whatever_the_console(tmp_path):
    r = proc.run([PY, "-c", "print('\\u674e')"], cwd=tmp_path, timeout=60)
    assert r.returncode == 0 and r.stdout.strip() == "\u674e"


def test_a_missing_program_gives_127_like_a_shell(tmp_path):
    r = proc.run(["no-such-program-cribrate"], cwd=tmp_path, timeout=10)
    assert r.returncode == proc.NOT_FOUND and "command not found" in r.stderr


def test_argv0_is_resolved_on_the_child_path(tmp_path):
    exe = Path(PY)
    name = exe.stem if os.name == "nt" else exe.name           # PATHEXT supplies .exe on Windows
    env = proc.child_env({"PATH": str(exe.parent), **({"SYSTEMROOT": os.environ["SYSTEMROOT"]}
                                                     if os.name == "nt" else {})})
    r = proc.run([name, "-c", "print(42)"], cwd=tmp_path, timeout=60, env=env)
    assert r.stdout.strip() == "42"
    r = proc.run([name, "-c", "print(42)"], cwd=tmp_path, timeout=60, env=dict(env, PATH=str(tmp_path)))
    assert r.returncode == proc.NOT_FOUND


@pytest.mark.skipif(os.name == "nt", reason="uses an executable script")
def test_a_relative_argv0_is_taken_from_the_working_directory(tmp_path):
    tools = tmp_path / "tools"
    tools.mkdir()
    (tools / "prog").write_text("#!/bin/sh\necho relative\n", encoding="utf-8")
    (tools / "prog").chmod(0o755)
    assert proc.resolve("tools/prog", tmp_path, {"PATH": ""}) == str(tools / "prog")
    assert proc.resolve("tools/absent", tmp_path, {"PATH": ""}) is None
    r = proc.run(["tools/prog"], cwd=tmp_path, timeout=60, env=proc.child_env({"PATH": "/bin:/usr/bin"}, windows=False))
    assert r.stdout.strip() == "relative"


def test_stdin_is_passed(tmp_path):
    r = proc.run([PY, "-c", "import sys; print(sys.stdin.read().upper())"], cwd=tmp_path, timeout=60, stdin=b"abc")
    assert r.stdout.strip() == "ABC"


GRANDCHILD = """
import subprocess, sys, time
subprocess.Popen([sys.executable, "-c",
    "import time, pathlib, sys; time.sleep(2); pathlib.Path(sys.argv[1]).write_text('alive')", sys.argv[1]])
time.sleep(60)
"""


def test_a_timeout_kills_the_whole_process_tree(tmp_path):
    marker = tmp_path / "grandchild-survived"
    (tmp_path / "parent.py").write_text(GRANDCHILD, encoding="utf-8")
    start = time.monotonic()
    r = proc.run([PY, "parent.py", str(marker)], cwd=tmp_path, timeout=1)
    assert r.timed_out and r.returncode == proc.TIMED_OUT and "timed out after 1 s" in r.stderr
    assert time.monotonic() - start < 20
    time.sleep(3)                         # the grandchild would have written the marker by now
    assert not marker.exists()


# ------------------------------- environment -------------------------------

def test_secrets_and_agent_sockets_are_removed():
    env = proc.child_env({"PATH": "/bin", "GITHUB_TOKEN": "x", "OPENAI_API_KEY": "x", "SSH_AUTH_SOCK": "/s",
                          "AWS_REGION": "x", "MY_PASSWORD": "x", "HOME": "/h"}, windows=False)
    assert set(env) == {"PATH", "HOME", "PYTHONDONTWRITEBYTECODE", "PYTHONIOENCODING"}
    assert env["PYTHONDONTWRITEBYTECODE"] == "1" and env["PYTHONIOENCODING"] == "utf-8"


def test_windows_keeps_what_child_processes_need(monkeypatch):
    base = {"SystemRoot": r"C:\Windows", "ComSpec": "cmd.exe", "PATHEXT": ".EXE", "TEMP": "t", "TMP": "t",
            "USERPROFILE": "u", "LOCALAPPDATA": "l", "APPDATA": "a", "Path": "p", "GH_TOKEN": "x"}
    env = proc.child_env(base, windows=True)
    assert {k for k in base if k != "GH_TOKEN"} <= set(env) and "GH_TOKEN" not in env
    monkeypatch.setattr(proc, "WINDOWS", True)                  # the default follows the platform flag
    assert "SystemRoot" in proc.child_env(base)


def test_the_keep_set_wins_over_the_secret_filter(monkeypatch):
    monkeypatch.setattr(proc, "SECRET", __import__("re").compile("TEMP|APPDATA"))
    assert {"TEMP", "APPDATA"} <= set(proc.child_env({"TEMP": "t", "APPDATA": "a"}, windows=True))
    assert not {"TEMP", "APPDATA"} & set(proc.child_env({"TEMP": "t", "APPDATA": "a"}, windows=False))


def test_an_explicit_pythonioencoding_is_respected():
    assert proc.child_env({"PYTHONIOENCODING": "latin-1"}, windows=False)["PYTHONIOENCODING"] == "latin-1"


# ---------------------------- checks on the new runner ----------------------------

def make(root, claim, files=None):
    root.mkdir(parents=True, exist_ok=True)
    (root / "cribrate.yml").write_text("project: t\n", encoding="utf-8")
    (root / "cribrate/claims").mkdir(parents=True, exist_ok=True)
    (root / "cribrate/claims/c.yml").write_text(textwrap.dedent(claim), encoding="utf-8")
    for name, text in (files or {}).items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(textwrap.dedent(text), encoding="utf-8")
    return Project(root)


def run_check(p, check_id="k"):
    from cribrate.checks import HANDLERS
    c = p.claim("c")
    spec = c.check(check_id)
    return HANDLERS[spec["type"]](p, c, spec)


def claim(checks):
    return "id: c\ntitle: T\nkind: computational\nstatement: S\nchecks:\n" + textwrap.indent(checks, "  ")


def test_a_command_check_with_an_argv_list(tmp_path):
    p = make(tmp_path, claim(f"- id: k\n  type: command\n  run: [{PY!r}, ok.py, \"caf\u00e9 \u674e\"]\n"
                              "  expect: \"\u674e\"\n"),
             {"ok.py": "import sys\nprint(sys.argv[1])\n"})
    res = run_check(p)
    assert res["status"] == "pass", res
    assert "ok.py" in res["summary"]


def test_a_values_check_and_a_differential_check_with_lists(tmp_path):
    files = {"f.py": "import sys\nprint(int(sys.argv[1]) * 2)\n", "g.py": "import sys\nprint(2 * int(sys.argv[1]))\n"}
    p = make(tmp_path, claim(
        f"- id: v\n  type: values\n  values:\n    - {{text: \"84\", run: [{PY!r}, f.py, \"42\"]}}\n"
        f"- id: d\n  type: differential\n  reference: [{PY!r}, f.py, \"{{input}}\"]\n"
        f"  candidate: [{PY!r}, g.py, \"{{input}}\"]\n  inputs: [1, 2, 3, 4, 5]\n"
    ).replace("statement: S", "statement: The answer is 84."), files)
    assert run_check(p, "v")["status"] == "pass"
    assert run_check(p, "d")["status"] == "pass"


def test_a_list_with_setup_lines_is_a_clear_error(tmp_path):
    p = make(tmp_path, claim(f"- id: k\n  type: command\n  run: [{PY!r}, ok.py]\n"), {"ok.py": "print(1)\n"})
    p.config["setup"] = "source env.sh"
    with pytest.raises(CribrateError, match="launcher"):
        run_check(p)


def test_the_shell_option_is_accepted_by_claim_files(tmp_path):
    if not shutil.which("sh"):
        pytest.skip("no sh on this machine")
    p = make(tmp_path, claim("- id: k\n  type: command\n  shell: sh\n  run: \"test 2 -gt 1\"\n"))
    assert run_check(p)["status"] == "pass"


def test_a_launcher_from_the_project_configuration(tmp_path):
    p = make(tmp_path, claim("- id: k\n  type: command\n  run: [\"-c\", \"print('via launcher')\"]\n"
                             "  expect: via launcher\n"))
    p.config["launcher"] = [PY]
    assert run_check(p)["status"] == "pass"


def test_the_launcher_counts_in_the_environment_digest_only_when_set(tmp_path):
    p = make(tmp_path, claim("- id: k\n  type: command\n  run: [x]\n"))
    check = p.claim("c").check("k")
    before = p.env_digest(check)
    p.config["launcher"] = ["uv", "run"]
    assert p.env_digest(check) != before


# --------------------------------- scratch copies ---------------------------------

def test_scratch_copy_handles_deep_paths_and_skips_tool_folders(tmp_path):
    root = tmp_path / "proj"
    deep = root.joinpath(*[f"level-{i:02d}-with-a-long-folder-name" for i in range(9)])
    deep.mkdir(parents=True)
    (deep / "data.txt").write_text("deep", encoding="utf-8")
    (root / ".venv" / "lib").mkdir(parents=True)
    (root / ".venv" / "lib" / "x.py").write_text("x", encoding="utf-8")
    p = make(root, claim("- id: k\n  type: command\n  run: [x]\n"))
    assert len(str(deep / "data.txt")) > 300
    tmp, copy = deterministic.scratch_copy(p)
    try:
        rel = (deep / "data.txt").relative_to(root)
        assert Path(deterministic.long_path(copy / rel)).read_text(encoding="utf-8") == "deep"
        assert not (copy / ".venv").exists()
        assert (copy / "cribrate" / "claims" / "c.yml").exists()
    finally:
        shutil.rmtree(deterministic.long_path(tmp), ignore_errors=True)


@pytest.mark.skipif(os.name == "nt", reason="symbolic links need extra rights on Windows")
def test_scratch_copy_follows_links_once(tmp_path):
    root = tmp_path / "proj"
    (root / "real").mkdir(parents=True)
    (root / "real" / "f.txt").write_text("f", encoding="utf-8")
    os.symlink(root / "real", root / "link")
    os.symlink(root, root / "real" / "loop")                   # a cycle must not hang the copy
    files = deterministic.all_files(root)
    assert "real/f.txt" in files and "link/f.txt" in files
    assert "link/loop/real/f.txt" not in files and len(files) < 10


def test_long_path_prefix_on_windows(monkeypatch):
    monkeypatch.setattr(deterministic.os, "name", "nt")
    monkeypatch.setattr(deterministic.os.path, "abspath", lambda p: p)
    assert deterministic.long_path(r"C:\a\b") == "\\\\?\\C:\\a\\b"
    assert deterministic.long_path("\\\\?\\C:\\a") == "\\\\?\\C:\\a"
    assert deterministic.long_path(r"\\server\share\x") == "\\\\?\\UNC\\server\\share\\x"


def test_the_run_lock_is_exclusive(tmp_path):
    p = make(tmp_path, claim("- id: k\n  type: command\n  run: [x]\n"))
    with p.lock():
        with pytest.raises(CribrateError, match="another"):
            with Project(tmp_path).lock():
                pass
    with p.lock():                     # released on exit
        pass


# ------------------------------------ encodings ------------------------------------

ROUND_TRIP = """
import json, locale, sys
from pathlib import Path
sys.path.insert(0, sys.argv[2])
enc = locale.getpreferredencoding(False)
if enc.lower().replace("-", "") in ("utf8",):
    print("SKIP " + enc); raise SystemExit
from cribrate.model import Project
root = Path(sys.argv[1])
(root / "cribrate" / "claims").mkdir(parents=True)
(root / "cribrate.yml").write_bytes(b"project: t\\n")
(root / "cribrate" / "claims" / "c.yml").write_bytes(
    "id: c\\ntitle: \\u0395\\u03bb\\u03bb\\u03b7\\u03bd\\u03b9\\u03ba\\u03ac \\u674e\\nkind: computational\\n"
    "statement: Gr\\u00fc\\u00dfe\\nchecks: []\\n".encode("utf-8"))
p = Project(root)
c = p.claim("c")
rec = p._person_record("answer", "c", "s" * 64, {"answer": "yes", "reason": "\\u674e \\u0391"}, [], by="\\u674e \\u0391")
p2 = Project(root)
[back] = p2.store.all("c")
assert not back.get("corrupt"), back
assert back["actor"]["name"] == "\\u674e \\u0391" and c.title.endswith("\\u674e")
data = next((root / "cribrate" / "records").rglob("*.json")).read_bytes()
data.decode("utf-8")
assert b"\\r" not in data
print("OK " + enc)
"""


def _latin1_locale():
    try:
        out = subprocess.run(["locale", "-a"], capture_output=True, text=True, timeout=10).stdout.split()
    except (OSError, subprocess.SubprocessError):
        return None
    for want in ("en_US.iso88591", "en_GB.iso88591", "de_DE.iso88591", "fr_FR.iso88591"):
        if want in out:
            return want
    return next((l for l in out if l.lower().endswith(("iso88591", "iso885915"))), None)


def test_records_round_trip_under_a_non_utf8_locale(tmp_path):
    """Non-Latin names survive under cp1252 (Windows) or Latin-1 (simulated on POSIX)."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("LC_", "LANG", "PYTHONUTF8", "PYTHONIOENCODING"))}
    env.update(PYTHONUTF8="0", PYTHONCOERCECLOCALE="0", CRIBRATE_HOME=str(tmp_path / "home"))
    if os.name != "nt":
        loc = _latin1_locale()
        if not loc:
            pytest.skip("no Latin-1 locale installed to simulate a cp1252 machine")
        env["LC_ALL"] = loc
    script = tmp_path / "rt.py"
    script.write_text(ROUND_TRIP, encoding="utf-8")
    proj = tmp_path / "proj"
    proj.mkdir()
    r = subprocess.run([PY, str(script), str(proj), str(SRC.parent)], capture_output=True, env=env, timeout=120)
    out = r.stdout.decode("ascii", "replace")
    if out.startswith("SKIP"):
        pytest.skip("the locale is UTF-8 here: " + out)
    assert r.returncode == 0 and out.startswith("OK"), r.stderr.decode("utf-8", "replace")


def _calls_without_encoding(path: Path):
    """open(), read_text() and write_text() calls in text mode without an explicit encoding."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        name = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""
        if name not in ("open", "read_text", "write_text") or (name != "open" and isinstance(f, ast.Name)):
            continue                                   # a bare read_text(...) is a local helper
        if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id in ("os", "urllib", "webbrowser"):
            continue
        if any(k.arg == "encoding" for k in node.keywords):
            continue
        mode = next((k.value for k in node.keywords if k.arg == "mode"), None)
        if mode is None and name == "open":
            pos = node.args[1:2] if isinstance(f, ast.Name) else node.args[0:1]
            mode = pos[0] if pos else None
        if isinstance(mode, ast.Constant) and isinstance(mode.value, str) and "b" in mode.value:
            continue
        yield f"{path.name}:{node.lineno}: {name}() without encoding="


# cli.py belongs to several workstreams; its remaining calls are fixed at integration.
PENDING: set = set()


def test_every_text_file_access_in_the_package_names_its_encoding():
    problems = [p for f in sorted(SRC.rglob("*.py")) if f.name not in PENDING for p in _calls_without_encoding(f)]
    assert not problems, "\n".join(problems)


def test_no_posix_only_modules_at_import_time():
    for f in sorted(SRC.rglob("*.py")):
        tree = ast.parse(f.read_text(encoding="utf-8"))
        for node in tree.body:                         # module level only: guarded local imports are fine
            names = [a.name for a in node.names] if isinstance(node, (ast.Import, ast.ImportFrom)) else []
            mod = node.module if isinstance(node, ast.ImportFrom) else None
            assert not {"fcntl", "termios", "pwd", "grp", "resource"} & set(names + [mod]), f"{f.name} imports a POSIX-only module"
        assert "os.killpg" not in f.read_text(encoding="utf-8") or f.name == "proc.py", f.name


def test_no_module_shadows_the_standard_library():
    """With `.` on PYTHONPATH (common on shared machines) and the package directory
    as the working directory, a module named like a stdlib module (numbers, decimal,
    json, ...) would be imported instead of the real one and crash cribrate."""
    import sys
    stdlib = getattr(sys, "stdlib_module_names", None)
    if stdlib is None:
        pytest.skip("sys.stdlib_module_names needs Python 3.10+")
    clashes = sorted(p.stem for p in SRC.rglob("*.py") if p.stem in stdlib)
    assert not clashes, f"modules named like the standard library: {clashes}"
