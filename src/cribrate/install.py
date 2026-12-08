"""`cribrate agents install` and `cribrate agents print`: connect assistants to cribrate.

Design v2, section 5.6.  Installation is at user level, so nothing is
written into the research repository.  For each assistant it registers the
`cribrate mcp` server and installs the short canonical instructions
(`assets/AGENTS.md`) and the Agent Skill (`assets/SKILL.md`).

Rules, all enforced here and tested:

* A dry run is the default: the plan is printed as a unified diff and
  nothing is written until ``--yes``.
* A user's existing entries are never overwritten.  JSON and TOML files are
  merged; markdown files get a marker-delimited managed block.  Only the
  ``cribrate`` entry or block is ever replaced, and only when cribrate wrote
  it; a ``cribrate`` entry of the user's own is refused.
* A symlinked file (dotfiles) is written through: the link stays and its
  target is changed.
* A TOML file is edited only when a TOML parser (``tomllib``, or ``tomli``
  before Python 3.11) can prove the edit changed nothing else.
* A file that does not parse is not touched: the install refuses and says
  which file.
* Every file that is changed is first copied to a timestamped backup next
  to it.
* Re-running the install with nothing changed writes nothing.

Configuration locations, as documented by each client (checked 2026-12):

* Claude Code: user-scope MCP servers live in ``~/.claude.json`` (top-level
  ``mcpServers``), equivalent to ``claude mcp add --transport stdio --scope
  user NAME -- CMD...``; personal skills in ``~/.claude/skills/NAME/SKILL.md``.
  https://code.claude.com/docs/en/mcp  https://code.claude.com/docs/en/skills
* Codex: ``[mcp_servers.NAME]`` with ``command``/``args`` in
  ``~/.codex/config.toml`` (``$CODEX_HOME`` when set); global instructions in
  ``~/.codex/AGENTS.md``; user skills in ``~/.agents/skills/NAME/SKILL.md``.
  https://developers.openai.com/codex/mcp (now learn.chatgpt.com/docs/extend/mcp)
  https://developers.openai.com/codex/guides/agents-md
  https://developers.openai.com/codex/skills
* Cursor (printed only): ``~/.cursor/mcp.json``, ``mcpServers``.
* Gemini CLI (printed only): ``~/.gemini/settings.json``, ``mcpServers``.
  https://geminicli.com/docs/tools/mcp-server/
* Antigravity (printed only): ``~/.gemini/config/mcp_config.json``, ``mcpServers``.
  https://antigravity.google/docs/mcp
* VS Code Copilot (printed only): user ``mcp.json`` (command "MCP: Open User
  Configuration"), top-level ``servers`` with ``type: stdio``.
  https://code.visualstudio.com/docs/agents/reference/mcp-configuration

These locations change between client releases; they are re-checked before
each cribrate release.
"""

from __future__ import annotations

import copy
import datetime
import difflib
import json
import os
import re
import shutil
import sys
import time
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Mapping

from . import __version__

NAME = "cribrate"
MD_BEGIN, MD_END = "<!-- cribrate:begin -->", "<!-- cribrate:end -->"
TOML_BEGIN = "# cribrate:begin (managed by `cribrate agents install`; this block is replaced on re-install)"
TOML_END = "# cribrate:end"
SKILL_MARK = "<!-- cribrate:managed -->"

INSTALLABLE = ("claude", "codex")
PRINTABLE = ("claude", "codex", "cursor", "antigravity", "gemini", "copilot", "generic")


class InstallError(Exception):
    """A plan that cannot be carried out safely; nothing was written."""


def asset(name: str) -> str:
    """The text of a packaged asset (`AGENTS.md`, `SKILL.md`), with LF line ends."""
    return resources.files("cribrate").joinpath("assets").joinpath(name).read_text(encoding="utf-8").replace("\r\n", "\n")


def instructions() -> str:
    """The canonical instruction text, without its markers."""
    return asset("AGENTS.md").rstrip("\n") + "\n"


def skill() -> str:
    """The Agent Skill file, ending with the marker that says cribrate wrote it."""
    return asset("SKILL.md").rstrip("\n") + "\n\n" + SKILL_MARK + "\n"


# --------------------------------- paths ----------------------------------

def user_home(env: Mapping[str, str] | None = None, platform: str | None = None) -> Path:
    """The user's home folder: ``%USERPROFILE%`` on Windows, ``$HOME`` elsewhere."""
    env = os.environ if env is None else env
    platform = sys.platform if platform is None else platform
    key = "USERPROFILE" if platform == "win32" else "HOME"
    if env.get(key):
        return Path(env[key])
    return Path.home()


def codex_home(home: Path, env: Mapping[str, str] | None = None) -> Path:
    """Codex's configuration folder: ``$CODEX_HOME``, else ``~/.codex``."""
    env = os.environ if env is None else env
    return Path(env["CODEX_HOME"]) if env.get("CODEX_HOME") else home / ".codex"


def server_command(launcher: str = "auto", *, platform: str | None = None) -> list[str]:
    """The argv an assistant runs to start the server, pinned to this cribrate.

    ``auto``: the absolute path of the installed `cribrate` script next to this
    Python (``cribrate.exe`` on Windows, since some clients do not resolve
    shims), else this Python with ``-m cribrate.cli``.  ``uvx``: a pinned
    ``uvx --from cribrate[mcp]==VERSION cribrate mcp``, never an unpinned one.
    """
    platform = sys.platform if platform is None else platform
    if launcher == "uvx":
        uvx = shutil.which("uvx") or ("uvx.exe" if platform == "win32" else "uvx")
        return [uvx, "--from", f"cribrate[mcp]=={__version__}", "cribrate", "mcp"]
    if launcher != "auto":
        raise InstallError(f"unknown launcher `{launcher}`; use auto or uvx")
    here = Path(sys.executable).parent
    name = "cribrate.exe" if platform == "win32" else "cribrate"
    for folder in (here, here / "Scripts"):            # a venv, or a Windows system install
        if (folder / name).is_file():
            return [str(folder / name), "mcp"]
    return [sys.executable, "-m", "cribrate.cli", "mcp"]


# --------------------------------- merging --------------------------------

def _eol(text: str) -> str:
    return "\r\n" if "\r\n" in text else "\n"


def _ours_json(entry) -> bool:
    """True when a ``cribrate`` server entry has the exact shape this install writes."""
    if not (isinstance(entry, dict) and set(entry) == {"type", "command", "args", "env"}
            and entry["type"] == "stdio" and entry["env"] == {} and isinstance(entry["command"], str)
            and isinstance(entry["args"], list) and all(isinstance(a, str) for a in entry["args"])):
        return False
    exe = re.split(r"[\\/]", entry["command"])[-1].lower()
    exe = exe[:-4] if exe.endswith(".exe") else exe
    args = entry["args"]
    return ((exe == NAME and args == ["mcp"])
            or (exe.startswith("python") and args == ["-m", "cribrate.cli", "mcp"])
            or (exe == "uvx" and len(args) == 4 and args[0] == "--from"
                and args[1].startswith(f"{NAME}[mcp]==") and args[2:] == [NAME, "mcp"]))


def merge_json(text: str | None, path: Path, key: str, entry: dict) -> str:
    """`text` (a JSON object, or None for a new file) with ``key.cribrate`` set
    to `entry`.  Every other entry is kept as it was.  Refuses when the file
    already has a ``cribrate`` entry that cribrate did not write."""
    data: dict = {}
    if text is not None and text.strip():
        try:
            data = json.loads(text.lstrip("﻿"))
        except json.JSONDecodeError as e:
            raise InstallError(f"{path} is not valid JSON (line {e.lineno}: {e.msg}); it was left alone. "
                               "Fix it, or add the entry by hand.") from None
        if not isinstance(data, dict):
            raise InstallError(f"{path} does not hold a JSON object; it was left alone.")
    servers = data.get(key, {})
    if not isinstance(servers, dict):
        raise InstallError(f"`{key}` in {path} is not an object; it was left alone.")
    if servers.get(NAME) == entry and text is not None:
        return text
    if NAME in servers and not _ours_json(servers[NAME]):
        raise InstallError(f"{path} already has a `{key}.{NAME}` entry that cribrate did not write; it was left "
                           "alone. Remove that entry, or keep it and skip this step.")
    data = copy.deepcopy(data)
    data.setdefault(key, {})[NAME] = entry
    try:
        return json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    except ValueError:                                    # 1e400 reads as infinity, which JSON cannot hold
        raise InstallError(f"{path} holds a number too large to write back as JSON; it was left alone. "
                           "Add the entry by hand.") from None


def toml_string(value: str) -> str:
    """A TOML basic string.  JSON's string escapes are a subset of TOML's."""
    return json.dumps(value, ensure_ascii=False)


def toml_block(command: list[str], eol: str = "\n") -> str:
    """The managed ``[mcp_servers.cribrate]`` table, between marker comments."""
    lines = [TOML_BEGIN, f"[mcp_servers.{NAME}]", f"command = {toml_string(command[0])}",
             "args = [" + ", ".join(toml_string(a) for a in command[1:]) + "]", TOML_END]
    return eol.join(lines) + eol


def _toml_parser():
    """`loads` of tomllib (Python 3.11+) or tomli, or None when neither is installed."""
    try:
        import tomllib                                   # Python 3.11+
    except ImportError:
        try:
            import tomli as tomllib                      # the same parser, for Python 3.10
        except ImportError:
            return None
    return tomllib.loads


def merge_toml(text: str | None, path: Path, command: list[str]) -> str:
    """`text` (a TOML file, or None) with the managed cribrate table added or
    replaced.  Refuses when the file does not parse, or when it already has a
    ``[mcp_servers.cribrate]`` that cribrate did not write."""
    loads = _toml_parser()
    if loads is None:
        raise InstallError(f"{path} is TOML, and this Python ({sys.version_info[0]}.{sys.version_info[1]}) has no "
                           "TOML parser to check the edit with; it was left alone. Install one "
                           "(pip install tomli) and run the install again, or add the entry by hand: "
                           "cribrate agents print --for codex")
    old = text or ""
    eol = _eol(old)
    block = toml_block(command, eol)
    begin, end = old.find(TOML_BEGIN), old.find(TOML_END)
    try:
        before = loads(old)
    except Exception as e:
        raise InstallError(f"{path} is not valid TOML ({e}); it was left alone. Fix it, or add the entry by hand.") \
            from None
    if begin >= 0 and end > begin:
        stop = end + len(TOML_END)
        if old[stop:stop + len(eol)] == eol:
            stop += len(eol)
        new = old[:begin] + block + old[stop:]
    elif begin >= 0 or end >= 0:
        raise InstallError(f"{path} has a broken cribrate block (one marker without the other); it was left "
                           "alone. Remove the cribrate lines and install again.")
    else:
        servers = before.get("mcp_servers", {})
        if isinstance(servers, dict) and NAME in servers:
            raise InstallError(f"{path} already has an [mcp_servers.{NAME}] entry that cribrate did not write; it "
                               "was left alone. Remove that entry, or keep it and skip this step.")
        sep = "" if not old or old.endswith(eol * 2) else eol if old.endswith(eol) else eol + eol
        new = old + sep + block
    try:                                                  # prove nothing else changed
        after = loads(new)
    except Exception as e:
        raise InstallError(f"adding the cribrate entry would make {path} invalid TOML ({e}); it was left "
                           "alone. Add the entry by hand.") from None
    ours = after.get("mcp_servers", {}).pop(NAME, None)
    if not after.get("mcp_servers") and "mcp_servers" not in before:
        after.pop("mcp_servers", None)
    if isinstance(before.get("mcp_servers"), dict):
        before = copy.deepcopy(before)
        before["mcp_servers"].pop(NAME, None)
    if after != before or ours != {"command": command[0], "args": command[1:]}:
        raise InstallError(f"merging into {path} would change entries other than cribrate's; it was left "
                           "alone. Add the entry by hand.")
    return new


def merge_markdown(text: str | None, path: Path, body: str) -> str:
    """`text` with the managed cribrate block added or replaced; the rest is kept."""
    old = text or ""
    eol = _eol(old)
    block = (MD_BEGIN + "\n" + body.rstrip("\n") + "\n" + MD_END + "\n").replace("\n", eol)
    begin, end = old.find(MD_BEGIN), old.find(MD_END)
    if begin >= 0 and end > begin:
        stop = end + len(MD_END)
        if old[stop:stop + len(eol)] == eol:
            stop += len(eol)
        return old[:begin] + block + old[stop:]
    if begin >= 0 or end >= 0:
        raise InstallError(f"{path} has a broken cribrate block (one marker without the other); it was left alone.")
    if not old:
        return block
    return old + (eol if old.endswith(eol) else eol + eol) + block


def merge_skill(text: str | None, path: Path) -> str:
    """The skill file.  An existing file is replaced only if cribrate wrote it."""
    new = skill()
    if text is not None and text != new and SKILL_MARK not in text:
        raise InstallError(f"{path} exists and was not written by cribrate; it was left alone.")
    return new if text is None or text.replace("\r\n", "\n") != new else text


# ---------------------------------- plan ----------------------------------

@dataclass
class Change:
    """One file the install would write."""
    path: Path
    old: str | None                 # None: the file does not exist yet
    new: str
    what: str                       # one plain-English line

    @property
    def changed(self) -> bool:
        return self.old != self.new

    def diff(self) -> str:
        """A unified diff of the change, with /-separated paths."""
        name = str(self.path).replace("\\", "/")
        lines = difflib.unified_diff((self.old or "").replace("\r\n", "\n").splitlines(keepends=True),
                                     self.new.replace("\r\n", "\n").splitlines(keepends=True),
                                     fromfile="/dev/null" if self.old is None else name, tofile=name)
        return "".join(x if x.endswith("\n") else x + "\n" for x in lines)


def _real(path: Path) -> Path:
    """`path` with symlinks followed, so a dotfiles link is written through, not replaced."""
    return Path(os.path.realpath(path))


def _read(path: Path) -> str | None:
    if not path.exists():
        return None
    try:
        with open(path, encoding="utf-8", newline="") as fh:
            return fh.read()
    except UnicodeDecodeError:
        raise InstallError(f"{path} is not UTF-8 text; it was left alone.") from None


def plan(targets: list[str], *, home: Path | None = None, env: Mapping[str, str] | None = None,
         command: list[str] | None = None) -> list[Change]:
    """Every file change needed to install cribrate for `targets`.  Reads, never writes."""
    env = os.environ if env is None else env
    home = user_home(env) if home is None else home
    command = command or server_command()
    unknown = [t for t in targets if t not in INSTALLABLE]
    if unknown:
        raise InstallError(f"cannot install for {', '.join(unknown)} yet; this version installs for "
                           f"{' and '.join(INSTALLABLE)}. For the others: cribrate agents print --for NAME")
    changes: list[Change] = []
    for t in targets:
        if t == "claude":
            p = _real(home / ".claude.json")
            entry = {"type": "stdio", "command": command[0], "args": command[1:], "env": {}}
            changes.append(Change(p, _read(p), merge_json(_read(p), p, "mcpServers", entry),
                                  "Claude Code: register the cribrate MCP server (user scope)"))
            p = _real(home / ".claude" / "CLAUDE.md")
            changes.append(Change(p, _read(p), merge_markdown(_read(p), p, instructions()),
                                  "Claude Code: the cribrate instructions, in a managed block"))
            p = _real(home / ".claude" / "skills" / NAME / "SKILL.md")
            changes.append(Change(p, _read(p), merge_skill(_read(p), p), "Claude Code: the cribrate skill"))
        elif t == "codex":
            ch = codex_home(home, env)
            p = _real(ch / "config.toml")
            changes.append(Change(p, _read(p), merge_toml(_read(p), p, command),
                                  "Codex: register the cribrate MCP server"))
            p = _real(ch / "AGENTS.md")
            changes.append(Change(p, _read(p), merge_markdown(_read(p), p, instructions()),
                                  "Codex: the cribrate instructions, in a managed block"))
            p = _real(home / ".agents" / "skills" / NAME / "SKILL.md")
            changes.append(Change(p, _read(p), merge_skill(_read(p), p), "Codex: the cribrate skill"))
    return changes


def backup_path(path: Path, now: datetime.datetime | None = None) -> Path:
    """A new, unused backup name next to `path`: NAME.cribrate-YYYYmmddTHHMMSSZ.bak."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    candidate, n = path.with_name(f"{path.name}.cribrate-{stamp}.bak"), 1
    while candidate.exists():
        n += 1
        candidate = path.with_name(f"{path.name}.cribrate-{stamp}-{n}.bak")
    return candidate


def _replace(src: Path, dst: Path) -> None:
    for attempt in range(10):                            # Windows: a scanner may hold the file a moment
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if sys.platform != "win32" or attempt == 9:
                raise
            time.sleep(0.05 * (attempt + 1))


def _unchanged(c: Change) -> None:
    if (_read(c.path) if c.path.exists() else None) != c.old:
        raise InstallError(f"{c.path} changed while installing (is the assistant running? quit it first); it was "
                           "left as it is now and nothing more was written. Run the install again.")


def apply(changes: list[Change]) -> list[tuple[Change, Path | None]]:
    """Write every changed file atomically, backing up each existing one first.
    Returns (change, backup or None) for each file written.

    The new text goes to a private temporary file (mode 0600, unique name)
    next to the target, which takes the target's mode just before the
    rename.  The target is compared with what was planned once more right
    before the rename, so a write by a running assistant is not lost.
    """
    import tempfile
    done = []
    for c in changes:
        if not c.changed:
            continue
        c.path.parent.mkdir(parents=True, exist_ok=True)
        _unchanged(c)
        backup = None
        if c.old is not None:
            backup = backup_path(c.path)
            shutil.copy2(c.path, backup)
        fd, name = tempfile.mkstemp(prefix=c.path.name + ".", suffix=".cribrate-tmp", dir=c.path.parent)
        tmp = Path(name)
        try:
            with open(fd, "w", encoding="utf-8", newline="") as fh:
                fh.write(c.new)
            if c.old is not None:
                shutil.copymode(c.path, tmp)
            elif c.path.suffix not in (".json", ".toml"):  # a new markdown file: the usual mode
                mask = os.umask(0)
                os.umask(mask)
                os.chmod(tmp, 0o666 & ~mask)
            _unchanged(c)
            _replace(tmp, c.path)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
        done.append((c, backup))
    return done


# --------------------------------- printing -------------------------------

def snippet(target: str, command: list[str] | None = None) -> str:
    """What to paste into one assistant's settings, for `cribrate agents print`."""
    command = command or server_command()
    home_s = "~"
    entry = {"command": command[0], "args": command[1:]}
    text = instructions()

    def js(obj) -> str:
        return json.dumps(obj, indent=2, ensure_ascii=False)

    if target not in PRINTABLE:
        raise InstallError(f"unknown assistant `{target}`; choose from {', '.join(PRINTABLE)}")
    if target == "claude":
        return ("Register the server (user scope), then restart Claude Code:\n\n"
                "  claude mcp add --transport stdio --scope user cribrate -- " + _shell(command) + "\n\n"
                f"Add these instructions to {home_s}/.claude/CLAUDE.md:\n\n{text}")
    if target == "codex":
        return (f"Add this to {home_s}/.codex/config.toml (or run: codex mcp add cribrate -- {_shell(command)}):\n\n"
                + toml_block(command) + f"\nAdd these instructions to {home_s}/.codex/AGENTS.md:\n\n{text}")
    if target == "cursor":
        return (f"Merge this into {home_s}/.cursor/mcp.json:\n\n" + js({"mcpServers": {NAME: entry}})
                + f"\n\nPaste these instructions into Cursor Settings > Rules (user rules):\n\n{text}")
    if target == "gemini":
        return (f"Merge this into {home_s}/.gemini/settings.json:\n\n" + js({"mcpServers": {NAME: entry}})
                + f"\n\nAdd these instructions to {home_s}/.gemini/GEMINI.md:\n\n{text}")
    if target == "antigravity":
        return (f"Merge this into {home_s}/.gemini/config/mcp_config.json (Settings > Manage MCP Servers > "
                "View raw config):\n\n" + js({"mcpServers": {NAME: entry}})
                + f"\n\nAdd these instructions to your global rules:\n\n{text}")
    if target == "copilot":
        return ("Run \"MCP: Open User Configuration\" in VS Code and merge this in:\n\n"
                + js({"servers": {NAME: {"type": "stdio", **entry}}})
                + f"\n\nPaste these instructions into your user instructions for Copilot:\n\n{text}")
    return ("Any assistant that speaks MCP over stdio can start the server with:\n\n  " + _shell(command)
            + "\n\nAssistants without MCP can run `cribrate scan REPORT --against DIR --json` instead.\n\n"
            f"Give the assistant these instructions:\n\n{text}")


def _shell(argv: list[str]) -> str:
    """argv as one line to show a person; quoted only where needed."""
    return " ".join(a if re.fullmatch(r"[\w@%+=:,./\\\[\]-]+", a) else '"' + a.replace('"', '\\"') + '"'
                    for a in argv)
