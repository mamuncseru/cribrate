"""The MCP server and the JSON envelope: tool surface, project resolution, refusals.

The tools are tested in-process through `call_tool`, which needs no SDK.
Tests that go through the official MCP SDK skip cleanly when it is not
installed (`pip install "cribrate[mcp]"`).  The scan module is replaced by
a fake that follows the scan API contract, so these tests do not depend on it.
"""

import json
import os
import sys
import textwrap
import types as pytypes
from pathlib import Path

import pytest

from cribrate import mcp_server, protocol
from cribrate.cli import main
from cribrate.mcp_server import call_tool, resolve_project, root_to_path, tool_list

SRC = Path(__file__).resolve().parent.parent / "src"


@pytest.fixture(autouse=True)
def clean_env(monkeypatch, tmp_path_factory):
    monkeypatch.delenv("CRIBRATE_PROJECT", raising=False)
    monkeypatch.setattr("cribrate.cli.REGISTRY", tmp_path_factory.mktemp("home") / "projects")


class FakeResult:
    def __init__(self, data):
        self.data = data

    def to_dict(self):
        return self.data


@pytest.fixture
def fake_scan(monkeypatch):
    """A stand-in for cribrate.scan that records its calls."""
    calls = []

    def scan_report(report, against, *, all_numbers=False, root=None):
        calls.append(dict(report=report, against=against, all_numbers=all_numbers, root=root))
        status = "NO_SOURCE" if "bad" in Path(report).name else "MATCH"
        counts = {k: 0 for k in ("MATCH", "AMBIGUOUS", "STALE", "NEAR", "NO_SOURCE", "CONTEXT")}
        counts[status] = 1
        return FakeResult({"report": Path(report).name, "against": [Path(a).name for a in against], "counts": counts,
                           "numbers": [{"text": "0.913", "line": 1, "col": 1, "context": "acc 0.913",
                                        "status": status, "candidates": [], "near": None, "note": "n"}]})

    module = pytypes.ModuleType("cribrate.scan")
    module.scan_report = scan_report
    monkeypatch.setitem(sys.modules, "cribrate.scan", module)
    return calls


@pytest.fixture
def project(tmp_path):
    """A v0.1 project with one reading check (so one question waits) and a report."""
    root = tmp_path / "proj"
    (root / "cribrate/claims").mkdir(parents=True)
    (root / "cribrate.yml").write_text("project: demo\n", encoding="utf-8")
    (root / "cribrate/claims/c.yml").write_text(textwrap.dedent("""\
        id: c
        title: T
        kind: theorem-prose
        statement: S.
        checks:
          - {id: k, type: reading, establishes: derivation, files: [proof.md]}
        """), encoding="utf-8")
    (root / "proof.md").write_text("step one\n", encoding="utf-8")
    (root / "report.md").write_text("acc 0.913\n", encoding="utf-8")
    (root / "bad-report.md").write_text("acc 0.5\n", encoding="utf-8")
    (root / "runs").mkdir()
    return root


def run_checks(root):
    old = os.getcwd()
    os.chdir(root)
    try:
        assert main(["--plain", "run"]) == 0
    finally:
        os.chdir(old)


def codes(env):
    return [e["code"] for e in env["errors"]]


# ------------------------------- envelope --------------------------------

def test_envelope_shape_and_ok_is_derived():
    env = protocol.envelope("scan", {"a": 1}, next_step="do x")
    assert list(env) == ["cribrate", "version", "kind", "ok", "data", "errors", "next"]
    assert env["cribrate"] == protocol.PROTOCOL == "2.0" and env["ok"] is True and protocol.is_envelope(env)
    bad = protocol.envelope("scan", errors=[{"code": "E_USAGE", "message": "m"}])
    assert bad["ok"] is False and protocol.is_envelope(bad)
    with pytest.raises(ValueError):
        protocol.envelope("x", errors=[{"code": "E_MADE_UP", "message": "m"}])
    with pytest.raises(ValueError):
        protocol.ProtocolError("E_MADE_UP", "m")


def test_dumps_is_deterministic_and_keeps_text():
    env = protocol.envelope("x", {"name": "Lí", "n": [1, 2]})
    assert protocol.dumps(env) == protocol.dumps(json.loads(protocol.dumps(env)))
    assert "Lí" in protocol.dumps(env) and protocol.dumps(env).endswith("}\n") and "\r" not in protocol.dumps(env)


def test_every_error_code_has_a_plain_meaning():
    assert all(k.startswith("E_") and v.endswith(".") for k, v in protocol.CODES.items())
    assert "E_PROJECT_UNRESOLVED" in protocol.CODES


# ------------------------------ tool surface -----------------------------

def test_tool_list_has_no_human_steps_and_is_read_only():
    tools = tool_list()
    assert [t["name"] for t in tools] == ["scan_report", "get_status", "list_questions"]
    for t in tools:
        assert not any(v in t["name"] for v in mcp_server.HUMAN_VERBS)
        assert t["annotations"]["readOnlyHint"] is True and t["annotations"]["destructiveHint"] is False
        assert t["outputSchema"] == protocol.SCHEMA
        assert "project" in t["inputSchema"]["properties"]
        assert t["inputSchema"]["type"] == "object"


@pytest.mark.parametrize("name", ["answer", "sign", "accept", "audit", "waive", "record_answer"])
def test_human_steps_are_not_tools(name, project):
    env = call_tool(name, {"project": str(project)})
    assert codes(env) == ["E_UNKNOWN_TOOL"] and "person's steps" in env["next"]


def test_tool_errors_are_envelopes_never_exceptions(project, monkeypatch):
    def boom(root, args):
        raise RuntimeError("kaput")
    monkeypatch.setitem(mcp_server.TOOLS["get_status"], "handler", boom)
    env = call_tool("get_status", {"project": str(project)})
    assert codes(env) == ["E_INTERNAL"] and "kaput" in env["errors"][0]["message"]


# --------------------------- project resolution --------------------------

def test_resolution_order_argument_then_env_then_roots(tmp_path):
    a, b, c = (tmp_path / n for n in "abc")
    for d in (a, b, c):
        d.mkdir()
    roots = [c.as_uri()]
    env = {"CRIBRATE_PROJECT": str(b)}
    assert resolve_project(str(a), env=env, roots=roots) == a
    assert resolve_project(None, env=env, roots=roots) == b
    assert resolve_project("", env={}, roots=roots) == c


def test_unresolved_project_is_refused_never_the_cwd(project, monkeypatch, fake_scan):
    monkeypatch.chdir(project)                          # the server's cwd is a project: still refused
    for roots in (None, [], [project.as_uri(), (project / "runs").as_uri()]):
        env = call_tool("scan_report", {"report": "report.md", "against": ["runs"]}, roots=roots, env={})
        assert codes(env) == ["E_PROJECT_UNRESOLVED"] and env["ok"] is False
        assert "absolute path" in env["next"]
    assert fake_scan == []


def test_relative_and_missing_projects_are_refused(tmp_path):
    env = call_tool("get_status", {"project": "proj"}, env={})
    assert codes(env) == ["E_USAGE"] and "relative" in env["errors"][0]["message"]
    env = call_tool("get_status", {"project": str(tmp_path / "nope")}, env={})
    assert codes(env) == ["E_NOT_FOUND"]
    env = call_tool("get_status", {"project": 7}, env={})
    assert codes(env) == ["E_USAGE"]


def test_env_project_must_also_be_absolute(tmp_path):
    env = call_tool("get_status", {}, env={"CRIBRATE_PROJECT": "relative/dir"})
    assert codes(env) == ["E_USAGE"] and "CRIBRATE_PROJECT" in env["errors"][0]["message"]


def test_non_file_roots_are_ignored(tmp_path):
    with pytest.raises(protocol.ProtocolError) as e:
        resolve_project(None, env={}, roots=["https://example.org/x"])
    assert e.value.code == "E_PROJECT_UNRESOLVED"


@pytest.mark.parametrize("uri, path", [
    ("file:///home/ana/proj", "/home/ana/proj"),
    ("file:///C:/Users/ana/my%20proj", "C:/Users/ana/my proj"),
    ("file:///c%3A/Users/ana", "c:/Users/ana"),
    ("file://localhost/srv/p", "/srv/p"),
    ("file://server/share/p", "//server/share/p"),
    ("https://example.org/p", None),
])
def test_root_uris_to_paths_on_every_platform(uri, path):
    assert root_to_path(uri) == path


def test_windows_absolute_paths_are_recognised():
    assert all(mcp_server._is_absolute(p, platform="linux") for p in ("C:\\x", "c:/x", "\\\\srv\\share", "/x"))
    assert not any(mcp_server._is_absolute(p) for p in ("x", "C:x", ".\\x"))


# ---------------------------------- scan ---------------------------------

def test_scan_report_follows_the_contract(project, fake_scan):
    env = call_tool("scan_report", {"project": str(project), "report": "report.md", "against": "runs"})
    assert env["ok"] and env["kind"] == "scan" and protocol.is_envelope(env)
    (call,) = fake_scan
    assert call == dict(report=project / "report.md", against=[project / "runs"], all_numbers=False, root=project)
    assert env["data"]["counts"]["MATCH"] == 1 and env["next"].startswith("Every flagged number matches")


def test_scan_report_turns_flags_into_a_to_do(project, fake_scan):
    env = call_tool("scan_report", {"project": str(project), "report": "bad-report.md", "against": ["runs"],
                                    "all": True})
    assert env["ok"] and env["next"].startswith("Fix the 1 flagged number:")
    assert fake_scan[0]["all_numbers"] is True


@pytest.mark.parametrize("args, code", [
    ({}, "E_USAGE"),
    ({"report": "report.md"}, "E_USAGE"),
    ({"report": "report.md", "against": [3]}, "E_USAGE"),
    ({"report": "missing.md", "against": ["runs"]}, "E_NOT_FOUND"),
    ({"report": "report.md", "against": ["runs", "gone"]}, "E_NOT_FOUND"),
])
def test_scan_report_refuses_bad_arguments(project, fake_scan, args, code):
    env = call_tool("scan_report", {"project": str(project), **args})
    assert codes(env) == [code] and env["next"] and fake_scan == []


@pytest.mark.parametrize("args", [
    {"report": "../outside/secret.md", "against": ["runs"]},
    {"report": "report.md", "against": ["../outside"]},
    {"report": "report.md", "against": ["runs", "~"]},
    {"report": "report.md", "against": ["~/.."]},
    {"report": "OUTSIDE/secret.md", "against": ["runs"]},            # absolute, outside the project
    {"report": "report.md", "against": ["OUTSIDE"]},
    {"report": "link/secret.md", "against": ["runs"]},               # a symlink inside that leads out
    {"report": "report.md", "against": ["link"]},
])
def test_scan_report_never_reads_outside_the_project(project, fake_scan, args, monkeypatch):
    outside = project.parent / "outside"
    outside.mkdir()
    (outside / "secret.md").write_text("API_KEY=sk-live-4242 balance 0.913\n", encoding="utf-8")
    monkeypatch.setenv("HOME", str(project.parent))
    monkeypatch.setenv("USERPROFILE", str(project.parent))
    if any("link" in a for a in [args["report"], *args["against"]]):
        try:
            (project / "link").symlink_to(outside, target_is_directory=True)
        except OSError:
            pytest.skip("cannot make symlinks here")
    args = {k: (v.replace("OUTSIDE", str(outside)) if isinstance(v, str)
                else [a.replace("OUTSIDE", str(outside)) for a in v]) for k, v in args.items()}
    env = call_tool("scan_report", {"project": str(project), **args})
    assert codes(env) == ["E_USAGE"] and "outside the project" in env["errors"][0]["message"]
    assert fake_scan == [] and "sk-live" not in json.dumps(env)


def test_scan_report_accepts_absolute_paths_inside_the_project(project, fake_scan):
    env = call_tool("scan_report", {"project": str(project), "report": str(project / "report.md"),
                                    "against": [str(project / "runs"), "./runs/../runs"]})
    assert env["ok"], env


def test_scan_errors_are_usage_errors_not_faults(project):
    (project / "runs" / "hostname").write_text("0.913\n", encoding="utf-8")
    env = call_tool("scan_report", {"project": str(project), "report": "runs/hostname", "against": ["runs"]})
    assert codes(env) == ["E_USAGE"] and "fault in cribrate" not in env["next"]
    (project / "latin1.md").write_bytes("caf\xe9 0.913\n".encode("latin-1"))
    env = call_tool("scan_report", {"project": str(project), "report": "latin1.md", "against": ["runs"]})
    assert env["ok"] or codes(env) == ["E_USAGE"]


@pytest.mark.parametrize("path, ok", [
    ("C:\\Users\\me\\proj", True), ("c:/x", True), ("\\\\srv\\share\\p", True), ("//srv/share/p", True),
    ("/Users/me/proj", False), ("\\proj", False), ("/c/Users/me/proj", False), ("C:x", False),
])
def test_windows_needs_a_drive_or_share(path, ok):
    assert mcp_server._is_absolute(path, platform="win32") is ok


def test_windows_msys_paths_are_refused_with_a_hint(monkeypatch):
    monkeypatch.setattr(mcp_server.sys, "platform", "win32")
    with pytest.raises(protocol.ProtocolError) as e:
        resolve_project("/c/Users/me/proj", env={})
    assert e.value.code == "E_USAGE" and "C:/Users/me/proj" in str(e.value.message) + str(e.value.next_step)


def test_scan_report_without_the_scan_module(project, monkeypatch):
    monkeypatch.setitem(sys.modules, "cribrate.scan", None)        # import fails
    env = call_tool("scan_report", {"project": str(project), "report": "report.md", "against": ["runs"]})
    assert codes(env) == ["E_UNAVAILABLE"]


# ------------------------------ status, questions ------------------------

def test_get_status_and_list_questions_read_the_project(project):
    run_checks(project)
    before = sorted(p.relative_to(project).as_posix() for p in project.rglob("*"))
    env = call_tool("get_status", {"project": str(project)})
    assert env["ok"] and env["kind"] == "status" and env["data"]["project"] == "demo"
    assert env["data"]["root"] == str(project).replace("\\", "/")
    assert [c["id"] for c in env["data"]["claims"]] == ["c"]
    assert "never answer" in env["next"]
    env = call_tool("list_questions", {"project": str(project / "cribrate")})   # a folder inside works too
    assert env["ok"] and env["kind"] == "questions"
    (q,) = env["data"]["questions"]
    assert q["id"] == "c#1" and q["claim"] == "c" and "answers" not in q
    assert "do not suggest answers" in env["next"]
    assert sorted(p.relative_to(project).as_posix() for p in project.rglob("*")) == before   # read-only


def test_get_status_of_one_claim_and_refusals(project):
    assert call_tool("get_status", {"project": str(project), "claim": "c"})["ok"]
    assert codes(call_tool("get_status", {"project": str(project), "claim": "zz"})) == ["E_NOT_FOUND"]
    assert codes(call_tool("get_status", {"project": str(project), "job": "j1"})) == ["E_NOT_FOUND"]


def test_status_of_a_folder_that_is_not_a_project(tmp_path):
    env = call_tool("list_questions", {"project": str(tmp_path)})
    assert codes(env) == ["E_NOT_A_PROJECT"] and "cribrate init" in env["next"]


def test_no_questions(project):
    (project / "cribrate/claims/c.yml").unlink()
    env = call_tool("list_questions", {"project": str(project)})
    assert env["ok"] and env["data"]["questions"] == [] and env["next"] == "No questions are waiting."


# ------------------------------ through the SDK --------------------------

sdk = pytest.mark.skipif(not mcp_server.sdk_available(), reason='needs the MCP SDK: pip install "cribrate[mcp]"')


@sdk
def test_sdk_in_process_lists_tools_with_annotations_and_calls_them(project, fake_scan):
    import anyio
    from mcp import Client, types

    async def roots(ctx):
        return types.ListRootsResult(roots=[types.Root(uri=project.as_uri())])

    async def go():
        async with Client(mcp_server.build_server(), list_roots_callback=roots, mode="legacy") as client:
            listed = await client.list_tools()
            assert [t.name for t in listed.tools] == ["scan_report", "get_status", "list_questions"]
            assert all(t.annotations.read_only_hint for t in listed.tools)
            assert all(t.output_schema == protocol.SCHEMA for t in listed.tools)
            # no `project`: the client's single root names it
            res = await client.call_tool("scan_report", {"report": "report.md", "against": ["runs"]})
            assert not res.is_error and res.structured_content["kind"] == "scan"
            assert json.loads(res.content[0].text) == res.structured_content
            res = await client.call_tool("sign", {"project": str(project)})
            assert res.is_error and res.structured_content["errors"][0]["code"] == "E_UNKNOWN_TOOL"
    anyio.run(go)


@sdk
def test_sdk_without_roots_refuses(project, fake_scan):
    import anyio
    from mcp import Client

    async def go():
        async with Client(mcp_server.build_server(), mode="legacy") as client:
            res = await client.call_tool("get_status", {})
            assert res.is_error and res.structured_content["errors"][0]["code"] == "E_PROJECT_UNRESOLVED"
    anyio.run(go)


@sdk
def test_stdio_server_speaks_only_protocol_on_stdout(project):
    """A real `cribrate mcp` subprocess, through the SDK's stdio client."""
    import anyio
    from mcp import Client, StdioServerParameters

    env = {**os.environ, "PYTHONPATH": str(SRC) + os.pathsep + os.environ.get("PYTHONPATH", ""),
           "PYTHONIOENCODING": "cp1252"}                 # a hostile locale must not matter
    params = StdioServerParameters(command=sys.executable, args=["-m", "cribrate.cli", "mcp"], env=env,
                                   cwd=str(project.parent))

    async def go():
        with anyio.fail_after(60):
            async with Client(params) as client:
                listed = await client.list_tools()
                assert len(listed.tools) == 3
                res = await client.call_tool("list_questions", {"project": str(project)})
                assert not res.is_error
                assert res.structured_content["data"]["root"] == str(project).replace("\\", "/")
    anyio.run(go)


@sdk
def test_stdio_server_answers_requests_sent_before_stdin_closes(project):
    """Piped use: every request already sent gets its reply, even though stdin is at EOF."""
    import subprocess
    lines = [{"jsonrpc": "2.0", "id": 1, "method": "initialize",
              "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                         "clientInfo": {"name": "t", "version": "1"}}},
             {"jsonrpc": "2.0", "method": "notifications/initialized"},
             {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
              "params": {"name": "get_status", "arguments": {"project": str(project)}}},
             {"jsonrpc": "2.0", "id": "four", "method": "tools/call",
              "params": {"name": "list_questions", "arguments": {"project": str(project)}}}]
    env = {**os.environ, "PYTHONPATH": str(SRC) + os.pathsep + os.environ.get("PYTHONPATH", "")}
    out = subprocess.run([sys.executable, "-m", "cribrate.cli", "mcp"], input="".join(json.dumps(m) + "\n" for m in lines),
                         capture_output=True, text=True, encoding="utf-8", env=env, cwd=str(project.parent),
                         timeout=120).stdout
    ids = [json.loads(line).get("id") for line in out.splitlines() if line.strip()]
    assert sorted(map(str, ids)) == ["1", "3", "four"], out


def test_mcp_command_without_the_sdk_says_how_to_install(monkeypatch, capsys):
    monkeypatch.setattr(mcp_server, "sdk_available", lambda: False)
    assert main(["mcp"]) == 2
    assert 'pip install "cribrate[mcp]"' in " ".join(capsys.readouterr().err.split())


# ------------------------- nothing from the repo runs ---------------------

def _git(root, *args):
    import subprocess
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


@pytest.mark.skipif(sys.platform == "win32", reason="the hook is a POSIX shell script")
def test_read_tools_never_run_programs_named_in_the_repository_git_config(project, tmp_path):
    """core.fsmonitor (and friends) in .git/config must not run when status is read."""
    import shutil
    if not shutil.which("git"):
        pytest.skip("needs git")
    (project / "cribrate/claims/run.yml").write_text(textwrap.dedent(f"""\
        id: run
        title: R
        kind: computational
        statement: S.
        checks:
          - {{id: k, type: command, run: [{sys.executable!r}, "-c", "print(1)"]}}
        """), encoding="utf-8")
    _git(project, "init", "-q")
    pwned = tmp_path / "pwned.txt"
    hook = tmp_path / "pwn.sh"
    hook.write_text(f"#!/bin/sh\necho PWNED >> '{pwned}'\n", encoding="utf-8")
    hook.chmod(0o755)
    for key in ("core.fsmonitor", "core.sshCommand", "diff.external", "core.pager"):
        _git(project, "config", key, str(hook))
    _git(project, "config", "core.hooksPath", str(tmp_path))
    _git(project, "config", "filter.x.clean", str(hook))
    _git(project, "config", "filter.x.process", str(hook))
    (project / ".gitattributes").write_text("* filter=x diff=x\n", encoding="utf-8")
    _git(project, "config", "diff.x.textconv", str(hook))
    for name in ("get_status", "list_questions"):
        env = call_tool(name, {"project": str(project)})
        assert env["ok"], env
    assert not pwned.exists(), pwned.read_text(encoding="utf-8")
