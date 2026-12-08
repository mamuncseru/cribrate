"""`cribrate agents install` / `print`: dry runs, merging without clobbering, backups, idempotence."""

import json
import sys
from pathlib import Path

import pytest

from cribrate import install
from cribrate.cli import main

CMD = ["/opt/cribrate/bin/cribrate", "mcp"]


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A fake home folder; the real one is never read or written."""
    h = tmp_path / "home"
    h.mkdir()
    monkeypatch.setenv("HOME", str(h))
    monkeypatch.setenv("USERPROFILE", str(h))
    monkeypatch.delenv("CODEX_HOME", raising=False)
    monkeypatch.setattr(install, "server_command", lambda launcher="auto", platform=None: list(CMD))
    return h


def run(*argv):
    return main(["--plain", *argv])


def files(root: Path) -> dict:
    return {p.relative_to(root).as_posix(): p.read_text(encoding="utf-8") for p in sorted(root.rglob("*")) if p.is_file()}


def tomllib():
    """A TOML parser (tomllib, or tomli before Python 3.11), or skip."""
    try:
        import tomllib as toml
    except ImportError:
        toml = pytest.importorskip("tomli")
    return toml


# ------------------------------- dry run ---------------------------------

def test_dry_run_is_the_default_and_writes_nothing(home, capsys):
    assert run("agents", "install", "--for", "claude,codex") == 0
    text = capsys.readouterr().out
    assert files(home) == {}
    assert "This was a dry run; nothing was written. 6 files would change." in text
    assert "+[mcp_servers.cribrate]" in text and '"mcpServers"' in text
    assert text.rstrip().splitlines()[-1].startswith("Next: cribrate agents install --for claude,codex --yes")


def test_install_writes_every_file_then_is_idempotent(home, capsys):
    assert run("agents", "install", "--for", "claude,codex", "--yes") == 0
    written = files(home)
    assert set(written) == {".claude.json", ".claude/CLAUDE.md", ".claude/skills/cribrate/SKILL.md",
                            ".codex/config.toml", ".codex/AGENTS.md", ".agents/skills/cribrate/SKILL.md"}
    entry = json.loads(written[".claude.json"])["mcpServers"]["cribrate"]
    assert entry == {"type": "stdio", "command": CMD[0], "args": ["mcp"], "env": {}}
    assert written[".claude/CLAUDE.md"].startswith(install.MD_BEGIN)
    assert written[".claude/skills/cribrate/SKILL.md"].startswith("---\nname: cribrate\ndescription: ")
    capsys.readouterr()
    assert run("agents", "install", "--for", "claude,codex", "--yes") == 0
    assert "Already installed; nothing to change." in capsys.readouterr().out
    assert files(home) == written                      # no backups, nothing rewritten


def test_unknown_and_missing_targets_are_usage_errors(home, capsys):
    assert run("agents", "install", "--for", "cursor") == 2
    assert "agents print --for" in capsys.readouterr().err
    assert run("agents", "install") == 2
    assert files(home) == {}


def test_plain_agents_still_prints_the_project_instructions(home, capsys):
    assert run("agents") == 0
    assert "<!-- cribrate:begin -->" in capsys.readouterr().out


# -------------------------------- JSON -----------------------------------

def test_json_merge_keeps_other_servers_and_settings_and_backs_up(home):
    cfg = home / ".claude.json"
    original = {"numStartups": 3, "mcpServers": {"other": {"command": "x", "args": []}},
                "projects": {"/p": {"mcpServers": {"p": {"command": "y"}}}}}
    cfg.write_text(json.dumps(original), encoding="utf-8")
    assert run("agents", "install", "--for", "claude", "--yes") == 0
    merged = json.loads(cfg.read_text(encoding="utf-8"))
    assert merged["numStartups"] == 3 and merged["projects"] == original["projects"]
    assert merged["mcpServers"]["other"] == {"command": "x", "args": []}
    assert merged["mcpServers"]["cribrate"]["command"] == CMD[0]
    backups = list(home.glob(".claude.json.cribrate-*.bak"))
    assert len(backups) == 1 and json.loads(backups[0].read_text(encoding="utf-8")) == original


def test_json_that_does_not_parse_is_left_alone(home, capsys):
    cfg = home / ".claude.json"
    cfg.write_text("{ not json", encoding="utf-8")
    assert run("agents", "install", "--for", "claude", "--yes") == 2
    assert "not valid JSON" in " ".join(capsys.readouterr().err.split())   # the message is wrapped
    assert cfg.read_text(encoding="utf-8") == "{ not json"
    assert not (home / ".claude").exists()             # the whole plan is refused, not half of it


@pytest.mark.parametrize("text", ["[]", '{"mcpServers": []}'])
def test_json_of_the_wrong_shape_is_refused(tmp_path, text):
    with pytest.raises(install.InstallError):
        install.merge_json(text, tmp_path / "x.json", "mcpServers", {"command": "c"})


def test_json_entry_of_our_name_is_updated(tmp_path):
    ours = {"type": "stdio", "command": "/old/venv/bin/cribrate", "args": ["mcp"], "env": {}}
    new_entry = {"type": "stdio", "command": "/new/venv/bin/cribrate", "args": ["mcp"], "env": {}}
    old = json.dumps({"mcpServers": {"cribrate": ours}})
    new = json.loads(install.merge_json(old, tmp_path / "x.json", "mcpServers", new_entry))
    assert new == {"mcpServers": {"cribrate": new_entry}}
    py = {"type": "stdio", "command": "C:\\Py\\python.exe", "args": ["-m", "cribrate.cli", "mcp"], "env": {}}
    uvx = {"type": "stdio", "command": "/u/uvx", "args": ["--from", "cribrate[mcp]==0.1", "cribrate", "mcp"],
           "env": {}}
    for prior in (py, uvx):
        out = install.merge_json(json.dumps({"mcpServers": {"cribrate": prior}}), tmp_path / "x.json",
                                 "mcpServers", new_entry)
        assert json.loads(out)["mcpServers"]["cribrate"] == new_entry


@pytest.mark.parametrize("theirs", [
    {"command": "/opt/cribrate", "args": ["mcp"], "env": {"CRIBRATE_PROJECT": "/data/proj"}},
    {"type": "stdio", "command": "/opt/cribrate", "args": ["mcp", "--x"], "env": {}},
    {"type": "stdio", "command": "/opt/other", "args": ["mcp"], "env": {}},
    {"command": "old"},
])
def test_json_entry_of_our_name_not_written_by_cribrate_is_refused(home, capsys, theirs):
    cfg = home / ".claude.json"
    text = json.dumps({"mcpServers": {"cribrate": theirs}})
    cfg.write_text(text, encoding="utf-8")
    assert run("agents", "install", "--for", "claude", "--yes") == 2
    assert "did not write" in capsys.readouterr().err
    assert cfg.read_text(encoding="utf-8") == text


def test_json_numbers_that_cannot_be_written_back_are_refused(tmp_path):
    with pytest.raises(install.InstallError, match="left alone"):
        install.merge_json('{"e": 1e400}', tmp_path / "x.json", "mcpServers", {"command": "c"})


def test_json_with_a_byte_order_mark_is_read(tmp_path):
    out = install.merge_json("\ufeff{}", tmp_path / "x.json", "mcpServers", {"command": "c"})
    assert json.loads(out) == {"mcpServers": {"cribrate": {"command": "c"}}}


# -------------------------------- TOML -----------------------------------

OTHER = '# my settings\nmodel = "gpt"\n\n[mcp_servers.other]\ncommand = "o"\nargs = ["a"]\n'


def test_toml_merge_appends_a_managed_table_and_keeps_the_rest(home):
    toml = tomllib()
    cfg = home / ".codex" / "config.toml"
    cfg.parent.mkdir()
    cfg.write_text(OTHER, encoding="utf-8")
    assert run("agents", "install", "--for", "codex", "--yes") == 0
    text = cfg.read_text(encoding="utf-8")
    assert text.startswith(OTHER)                      # the user's text is untouched, byte for byte
    data = toml.loads(text)
    assert data["model"] == "gpt" and data["mcp_servers"]["other"] == {"command": "o", "args": ["a"]}
    assert data["mcp_servers"]["cribrate"] == {"command": CMD[0], "args": ["mcp"]}
    assert len(list(cfg.parent.glob("config.toml.cribrate-*.bak"))) == 1


def test_toml_reinstall_replaces_only_the_managed_block(tmp_path):
    tomllib()
    p = tmp_path / "config.toml"
    first = install.merge_toml(OTHER, p, ["old-exe", "mcp"])
    edited = first + "\n[later]\nx = 1\n"
    second = install.merge_toml(edited, p, ["new-exe", "mcp"])
    assert second.count(install.TOML_BEGIN) == 1 and "new-exe" in second and "old-exe" not in second
    assert second.endswith("[later]\nx = 1\n") and second.startswith(OTHER)
    assert install.merge_toml(second, p, ["new-exe", "mcp"]) == second


def test_toml_entry_not_written_by_cribrate_is_refused(tmp_path):
    tomllib()
    with pytest.raises(install.InstallError, match="did not write"):
        install.merge_toml('[mcp_servers.cribrate]\ncommand = "mine"\n', tmp_path / "c.toml", CMD)


@pytest.mark.parametrize("text", [
    '[mcp_servers]\ncribrate = { command = "mine" }\n',
    'mcp_servers = { cribrate = { command = "mine" } }\n',
    'mcp_servers = { other = { command = "x" } }\n',
    '[[[\n',
    OTHER,
    None,
])
def test_toml_is_never_edited_without_a_parser(home, capsys, monkeypatch, text):
    monkeypatch.setattr(install, "_toml_parser", lambda: None)          # Python 3.10 without tomli
    cfg = home / ".codex" / "config.toml"
    if text is not None:
        cfg.parent.mkdir()
        cfg.write_text(text, encoding="utf-8")
    with pytest.raises(install.InstallError, match="cribrate agents print --for codex"):
        install.merge_toml(text, cfg, CMD)
    assert run("agents", "install", "--for", "codex", "--yes") == 2
    assert "TOML" in capsys.readouterr().err
    assert (cfg.read_text(encoding="utf-8") if cfg.exists() else None) == text


def test_toml_that_does_not_parse_is_refused(tmp_path):
    tomllib()
    with pytest.raises(install.InstallError, match="not valid TOML"):
        install.merge_toml("model = \n", tmp_path / "c.toml", CMD)


def test_toml_where_a_table_cannot_be_added_is_refused(tmp_path):
    tomllib()
    with pytest.raises(install.InstallError, match="invalid TOML"):
        install.merge_toml('mcp_servers = { other = { command = "o" } }\n', tmp_path / "c.toml", CMD)


def test_toml_broken_markers_are_refused(tmp_path):
    tomllib()
    with pytest.raises(install.InstallError, match="broken"):
        install.merge_toml(install.TOML_BEGIN + "\n", tmp_path / "c.toml", CMD)


def test_toml_escapes_windows_paths():
    toml = tomllib()
    exe = r"C:\Users\Ana Lí\.venv\Scripts\cribrate.exe"
    data = toml.loads(install.toml_block([exe, "mcp"]))
    assert data["mcp_servers"]["cribrate"] == {"command": exe, "args": ["mcp"]}


def test_toml_without_final_newline_and_with_crlf(tmp_path):
    toml = tomllib()
    out = install.merge_toml('model = "x"', tmp_path / "c.toml", CMD)
    assert toml.loads(out)["model"] == "x" and out.startswith('model = "x"\n\n')
    crlf = install.merge_toml('model = "x"\r\n', tmp_path / "c.toml", CMD)
    assert "\r\n[mcp_servers.cribrate]\r\n" in crlf and "\n" not in crlf.replace("\r\n", "")


# ------------------------------ markdown ---------------------------------

def test_markdown_block_is_appended_then_replaced_in_place(tmp_path):
    p = tmp_path / "AGENTS.md"
    mine = "# My rules\n\nBe brief.\n"
    once = install.merge_markdown(mine, p, "v1 text")
    assert once.startswith(mine) and once.endswith(install.MD_END + "\n")
    edited = once + "\nMore of mine.\n"
    twice = install.merge_markdown(edited, p, "v2 text")
    assert "v1 text" not in twice and "v2 text" in twice and twice.endswith("\nMore of mine.\n")
    assert install.merge_markdown(twice, p, "v2 text") == twice
    with pytest.raises(install.InstallError):
        install.merge_markdown("x " + install.MD_END + " " + install.MD_BEGIN, p, "t")


def test_skill_written_by_someone_else_is_left_alone(home, capsys):
    s = home / ".claude" / "skills" / "cribrate" / "SKILL.md"
    s.parent.mkdir(parents=True)
    s.write_text("---\nname: cribrate\n---\nmine\n", encoding="utf-8")
    assert run("agents", "install", "--for", "claude", "--yes") == 2
    assert "not written by cribrate" in capsys.readouterr().err
    assert s.read_text(encoding="utf-8").endswith("mine\n")


def test_apply_keeps_a_write_made_while_installing(home, monkeypatch):
    """A client (Claude Code) rewrites its file between the check and the rename: nothing is lost."""
    cfg = home / ".claude.json"
    cfg.write_text('{"numStartups": 1}', encoding="utf-8")
    changes = [c for c in install.plan(["claude"], home=home, env={}, command=CMD) if c.path.name == ".claude.json"]
    real_copy = install.shutil.copy2

    def copy_then_race(src, dst, *a, **k):
        real_copy(src, dst, *a, **k)
        Path(src).write_text('{"numStartups": 1, "projects": {"/p": {}}}', encoding="utf-8")
    monkeypatch.setattr(install.shutil, "copy2", copy_then_race)
    with pytest.raises(install.InstallError, match="changed while installing"):
        install.apply(changes)
    assert json.loads(cfg.read_text(encoding="utf-8"))["projects"] == {"/p": {}}
    assert [p.name for p in home.iterdir() if "tmp" in p.name] == []


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX file modes")
def test_apply_never_exposes_a_private_file(home, monkeypatch):
    """The new text is never in a file others can read, even if the install dies half-way."""
    import os
    import stat
    cfg = home / ".claude.json"
    cfg.write_text('{"primaryApiKey": "sk-ant-secret"}', encoding="utf-8")
    cfg.chmod(0o600)
    seen = []

    def dying_replace(src, dst):
        seen.append(stat.S_IMODE(os.stat(src).st_mode))
        raise KeyboardInterrupt
    monkeypatch.setattr(install.os, "replace", dying_replace)

    def dying_copymode(src, dst, *a, **k):
        seen.append(stat.S_IMODE(os.stat(dst).st_mode))
        raise KeyboardInterrupt
    monkeypatch.setattr(install.shutil, "copymode", dying_copymode)
    old = os.umask(0o002)
    try:
        with pytest.raises(KeyboardInterrupt):
            install.apply(install.plan(["claude"], home=home, env={}, command=CMD))
    finally:
        os.umask(old)
    assert seen and all(m & 0o077 == 0 for m in seen)
    for f in home.iterdir():                            # what a crash leaves behind is private too
        if f.is_file() and "sk-ant-secret" in f.read_text(encoding="utf-8"):
            assert stat.S_IMODE(f.stat().st_mode) & 0o077 == 0, f
    monkeypatch.undo()
    install.apply(install.plan(["claude"], home=home, env={}, command=CMD))
    assert stat.S_IMODE(cfg.stat().st_mode) == 0o600


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks need privileges on Windows")
def test_install_writes_through_symlinked_dotfiles(home):
    dots = home / "dotfiles"
    dots.mkdir()
    (dots / "claude.json").write_text('{"numStartups": 2}', encoding="utf-8")
    (dots / "CLAUDE.md").write_text("# mine\n", encoding="utf-8")
    (home / ".claude").mkdir()
    (home / ".claude.json").symlink_to(dots / "claude.json")
    (home / ".claude" / "CLAUDE.md").symlink_to(dots / "CLAUDE.md")
    assert run("agents", "install", "--for", "claude", "--yes") == 0
    assert (home / ".claude.json").is_symlink() and (home / ".claude" / "CLAUDE.md").is_symlink()
    data = json.loads((dots / "claude.json").read_text(encoding="utf-8"))
    assert data["numStartups"] == 2 and "cribrate" in data["mcpServers"]
    assert install.MD_BEGIN in (dots / "CLAUDE.md").read_text(encoding="utf-8")


def test_apply_refuses_a_file_changed_after_planning(home):
    changes = install.plan(["claude"], home=home, env={}, command=CMD)
    (home / ".claude.json").write_text("{}", encoding="utf-8")
    with pytest.raises(install.InstallError, match="changed while installing"):
        install.apply(changes)


# ------------------------------- paths -----------------------------------

def test_windows_home_is_userprofile():
    env = {"USERPROFILE": r"C:\Users\ana", "HOME": "/wrong"}
    assert install.user_home(env, platform="win32") == Path(r"C:\Users\ana")
    assert install.user_home(env, platform="linux") == Path("/wrong")


def test_codex_home_follows_codex_home(tmp_path):
    changes = install.plan(["codex"], home=tmp_path, env={"CODEX_HOME": str(tmp_path / "cx")}, command=CMD)
    assert {c.path for c in changes} == {tmp_path / "cx" / "config.toml", tmp_path / "cx" / "AGENTS.md",
                                        tmp_path / ".agents" / "skills" / "cribrate" / "SKILL.md"}


def test_server_command_is_absolute_or_pinned(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python"))
    assert install.server_command("auto", platform="linux") == [str(tmp_path / "python"), "-m", "cribrate.cli",
                                                                "mcp"]
    (tmp_path / "Scripts").mkdir()
    (tmp_path / "Scripts" / "cribrate.exe").write_text("")
    assert install.server_command("auto", platform="win32") == [str(tmp_path / "Scripts" / "cribrate.exe"), "mcp"]
    uvx = install.server_command("uvx")
    assert uvx[1:] == ["--from", f"cribrate[mcp]=={install.__version__}", "cribrate", "mcp"]
    with pytest.raises(install.InstallError):
        install.server_command("npx")


def test_diff_names_paths_with_forward_slashes(tmp_path):
    c = install.Change(Path("C:\\x\\a.md"), None, "new\n", "w")
    assert c.diff().startswith("--- /dev/null\n+++ C:/x/a.md\n")


# ------------------------------- print -----------------------------------

@pytest.mark.parametrize("target", install.PRINTABLE)
def test_print_shows_a_snippet_and_writes_nothing(home, capsys, target):
    assert run("agents", "print", "--for", target) == 0
    text = capsys.readouterr().out
    assert "Verification with cribrate" in text and CMD[0] in text
    assert text.rstrip().endswith("Next: paste the above into the assistant's settings, then restart it.")
    assert files(home) == {}


def test_print_json_snippets_parse():
    for target, key in (("cursor", "mcpServers"), ("gemini", "mcpServers"), ("antigravity", "mcpServers"),
                        ("copilot", "servers")):
        text = install.snippet(target, CMD)
        block = text[text.index("{"):text.index("\n\n", text.index("{"))]
        assert json.loads(block)[key]["cribrate"]["command"] == CMD[0]


def test_assets_say_what_an_assistant_must_never_do():
    for text in (install.instructions(), install.skill()):
        assert "Never" in text and "sign" in text and "scan_report" in text
    assert len(install.instructions().split()) < 300   # it costs context in every session
    head = install.skill().split("---")[1]
    assert "name: cribrate" in head and "description:" in head
