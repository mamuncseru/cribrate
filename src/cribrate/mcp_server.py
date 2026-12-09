"""`cribrate mcp`: the MCP server that lets any AI assistant use cribrate.

Design v2, section 5.2.  The server speaks MCP over stdio and is built on
the official `mcp` Python SDK, installed as the optional extra
``pip install "cribrate[mcp]"``.

The tool surface is defined here, independent of the SDK: `TOOLS` lists the
tools, `call_tool()` runs one and always returns a JSON envelope
(`cribrate.protocol`).  `build_server()` and `serve()` are the only parts
that touch the SDK, so the tools can be tested, and reused by other clients,
without it.

Two rules shape the surface:

* **No human steps on the agent surface.**  There is no tool that answers,
  signs, accepts, kills, allows, audits or waives anything, and none that
  edits records or weakens a check.  Every v0.2a tool is read-only.
* **Explicit project.**  Assistants often start servers in the home
  directory, so the server never uses its own working directory.  The
  project is, in order: the tool's `project` argument; the
  ``CRIBRATE_PROJECT`` environment variable; the single root the client
  declared through MCP roots.  Otherwise the call is refused with
  ``E_PROJECT_UNRESOLVED``.
"""

from __future__ import annotations

import json
import logging
import os
import re
import sys
import warnings
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import unquote, urlparse

from . import __version__
from .protocol import ProtocolError, dumps, envelope, error_envelope, SCHEMA as ENVELOPE_SCHEMA

log = logging.getLogger("cribrate.mcp")

ENV_PROJECT = "CRIBRATE_PROJECT"

# Words naming a person's judgement.  No tool name may contain one; a test
# and the check at the bottom of this module enforce it.
HUMAN_VERBS = ("answer", "sign", "accept", "reject", "kill", "allow", "audit", "waive", "approve", "next")

INSTRUCTIONS = (
    "cribrate checks the numbers and claims in research reports. Pass `project` (the absolute path of the "
    "project folder) to every tool. Before handing a report in, call scan_report and fix every number it flags. "
    "You prepare checks; you never answer, sign or accept anything: those are the person's steps and are not "
    "available here."
)

READ_ONLY = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}

PROJECT_ARG = {
    "type": "string",
    "description": "Absolute path of the project folder. Optional only when the server was started with "
                   "CRIBRATE_PROJECT or the client declares exactly one root.",
}


# ------------------------------- resolution -------------------------------

def root_to_path(uri: str) -> str | None:
    """The local path named by a `file://` root URI, or None for other schemes.

    Pure string work, so Windows URIs (``file:///C:/Users/x``, UNC
    ``file://server/share``) are handled the same on every platform.
    """
    parsed = urlparse(uri)
    if parsed.scheme != "file":
        return None
    path = unquote(parsed.path)
    if parsed.netloc and parsed.netloc.lower() != "localhost":
        return f"//{parsed.netloc}{path}"                      # UNC share
    if re.match(r"^/[A-Za-z]:", path):                          # /C:/Users/x -> C:/Users/x
        path = path[1:]
    return path or None


def _is_absolute(text: str, platform: str | None = None) -> bool:
    """Absolute on this platform.

    Everywhere a Windows `C:\\x` or `C:/x` or a UNC `\\\\server\\x` counts.  A
    POSIX `/x` counts except on Windows, where a path without a drive or a
    share (`/Users/x`, `\\x`, git-bash `/c/x`) would be resolved against the
    server's current drive.
    """
    platform = sys.platform if platform is None else platform
    if re.match(r"^[A-Za-z]:[\\/]", text) or re.match(r"^[\\/]{2}[^\\/]", text):
        return True
    return platform != "win32" and text.startswith(("/", "\\"))


def _absolute_hint(text: str) -> str:
    """What to write instead of a path that is not absolute here."""
    m = re.match(r"^[\\/]([A-Za-z])(?:[\\/](.*))?$", text)
    if sys.platform == "win32" and m:                   # git-bash style /c/Users/x
        return f"Give the path with its drive, e.g. `{m.group(1).upper()}:/{m.group(2) or ''}`."
    if sys.platform == "win32" and text.startswith(("/", "\\")):
        return "Give the path with its drive or share, e.g. `C:/Users/you/project`."
    return "Give the absolute path of the project folder."


def resolve_project(project: str | None, *, env: Mapping[str, str] | None = None,
                    roots: list[str] | None = None) -> Path:
    """Work out the project folder for a tool call, or raise ProtocolError.

    Order (design 5.2): the explicit `project` argument; then the
    ``CRIBRATE_PROJECT`` environment variable; then the client's MCP roots
    when there is exactly one.  The server's own working directory is never
    used.  `roots` holds root URIs (``file://...``) as the client sent them.
    """
    env = os.environ if env is None else env
    source = "the `project` argument"
    if not project:
        project, source = env.get(ENV_PROJECT) or None, ENV_PROJECT
    if not project:
        paths = [p for p in (root_to_path(r) for r in roots or []) if p]
        if len(paths) == 1:
            project, source = paths[0], "the client's root"
        else:
            why = ("the client declared several roots: " + ", ".join(paths) if paths
                   else "no project was given and the client declared no roots")
            raise ProtocolError(
                "E_PROJECT_UNRESOLVED",
                f"Which project? {why}. cribrate never guesses from the folder the server was started in.",
                "Call the tool again with `project` set to the absolute path of the project folder.")
    project = os.path.expanduser(str(project))
    if not _is_absolute(project):
        raise ProtocolError("E_USAGE", f"{source} is `{project}`, which is "
                            + ("a relative path" if not project.startswith(("/", "\\")) else "missing its drive")
                            + ". It would "
                            "be read against the server's own folder or drive, which is usually not the project.",
                            _absolute_hint(project))
    path = Path(project)
    if not path.is_dir():
        raise ProtocolError("E_NOT_FOUND", f"{source} names `{project}`, which is not a folder.",
                            "Check the path and call the tool again.")
    return path


def _slash(path: Path | str) -> str:
    return str(path).replace("\\", "/")


def _inside(project: Path, given: str, name: str) -> Path:
    """A path given by the agent, relative to the project (or absolute), that
    must stay inside the project once `..`, `~` and symlinks are resolved.

    The server reads with the person's rights and outside the client's own
    file permissions, so it reads nothing the project does not hold.
    """
    expanded = os.path.expanduser(given)
    path = Path(expanded) if _is_absolute(expanded) else project / expanded
    try:
        path.resolve().relative_to(project.resolve())
    except (ValueError, OSError):
        raise ProtocolError("E_USAGE", f"`{name}` is `{given}`, which is outside the project "
                            f"`{_slash(project)}`. scan_report reads only files in the project.",
                            f"Pass a path inside the project for `{name}`, relative to the project folder.") \
            from None
    return path


# --------------------------------- tools ----------------------------------

def _str_list(value: Any, name: str) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, list) and all(isinstance(v, str) for v in value):
        return list(value)
    raise ProtocolError("E_USAGE", f"`{name}` must be a path or a list of paths.", f"Fix `{name}` and call again.")


def _globs(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        value = [value]
    if isinstance(value, list) and all(isinstance(v, str) and v for v in value):
        return list(value)
    raise ProtocolError("E_USAGE", "`exclude` must be a list of glob patterns, e.g. [\"**/fplll-strategies\"].",
                        "Fix `exclude` and call again.")


def tool_scan_report(project: Path, args: dict) -> dict:
    """Find result-like numbers in a report and match each to an artifact."""
    report = args.get("report")
    if not isinstance(report, str) or not report:
        raise ProtocolError("E_USAGE", "`report` is required: the path of the report to scan.",
                            "Call scan_report with `report` and `against`.")
    against = _str_list(args.get("against"), "against")
    if not against:
        raise ProtocolError("E_USAGE", "`against` is required: the folders or files holding the results.",
                            "Call scan_report again with `against` set, e.g. [\"runs\"].")
    report_path = _inside(project, report, "report")
    if not report_path.is_file():
        raise ProtocolError("E_NOT_FOUND", f"No report at `{_slash(report_path)}`.", "Check the path and call again.")
    exclude = _globs(args.get("exclude"))
    against_paths = [_inside(project, a, "against") for a in against]
    missing = [_slash(a) for a in against_paths if not a.exists()]
    if missing:
        raise ProtocolError("E_NOT_FOUND", "Nothing at " + ", ".join(f"`{m}`" for m in missing) + ".",
                            "Check the paths in `against` and call again.")
    try:
        from .scan import scan_report
    except ImportError:
        raise ProtocolError("E_UNAVAILABLE", "This cribrate has no scan module.",
                            "Upgrade cribrate, or run `cribrate scan --help` to check.") from None
    try:
        from .scan import ScanError
    except ImportError:                                  # a scan module without its error class
        ScanError = ()                                   # type: ignore[assignment]  # noqa: N806
    try:
        kwargs = {"exclude": exclude} if exclude else {}
        result = scan_report(report_path, against_paths, all_numbers=bool(args.get("all", False)), root=project,
                             **kwargs)
    except ScanError as e:                               # a bad argument, not a fault in cribrate
        raise ProtocolError("E_USAGE", str(e), "Pass a Markdown (.md) or LaTeX (.tex) report in UTF-8, the "
                            "folders or files holding the results and valid `exclude` globs, then call "
                            "scan_report again.") from None
    data = result.to_dict()
    counts = data.get("counts", {})
    todo = sum(counts.get(k, 0) for k in ("NO_SOURCE", "STALE", "NEAR", "AMBIGUOUS"))
    if todo:
        step = (f"Fix the {todo} flagged number{'s' * (todo > 1)}: correct the value, or point it to the file "
                "that produced it; then call scan_report again. Tell the person about any you cannot fix.")
    else:
        step = "Every flagged number matches a source file. Hand the report in."
    return envelope("scan", data, next_step=step)


def _project(root: Path):
    """The v0.1 project at `root` (or the folder above it that has cribrate.yml)."""
    from .model import CribrateError, Project
    try:
        return Project(root, strict=False)
    except CribrateError as e:
        raise ProtocolError("E_NOT_A_PROJECT", str(e),
                            "Ask the person to run `cribrate init` in the project, or pass the right folder.") from None


def tool_get_status(project: Path, args: dict) -> dict:
    """State of the project, or of one claim, with machine-readable reasons."""
    if args.get("job"):
        raise ProtocolError("E_NOT_FOUND", f"No job `{args['job']}`: this cribrate starts no jobs yet.",
                            "Call get_status without `job`.")
    from .cli import status_data
    from .model import CribrateError
    p = _project(project)
    claim = args.get("claim")
    try:
        claims = [p.claim(claim)] if claim else list(p.claims.values())
    except CribrateError as e:
        raise ProtocolError("E_NOT_FOUND", str(e), "Call get_status without `claim` to list them.") from None
    rows = status_data(p, claims)
    broken = [f"{c['id']}/{k}" for c in rows for k, s in c["checks"].items() if s["status"] in ("fail", "vacuous",
                                                                                                "missing")]
    stale = [c["id"] for c in rows if any(s["status"] in ("pending", "out of date", "error") for s in c["checks"].values())]
    waiting = sum(q["state"] in ("open", "conflict") for c in rows for q in c["questions"])
    if p.errors:
        step = "A claim file has an error (see `errors` in data). Fix it, then run `cribrate lint`."
    elif broken:
        step = f"Fix what `{broken[0]}` reports, then run `cribrate run`."
    elif stale:
        step = f"Checks of `{stale[0]}` are out of date or not run: run `cribrate run`."
    elif waiting:
        step = (f"{waiting} question{'s' * (waiting > 1)} wait for the person. Call list_questions and fix what "
                "they point at if you can; never answer them.")
    else:
        step = "Nothing for you to fix. Tell the person what is ready for them to read."
    data = {"project": p.config.get("project", p.root.name), "root": _slash(p.root), "errors": p.errors,
            "claims": rows}
    return envelope("status", data, next_step=step)


def tool_list_questions(project: Path, args: dict) -> dict:
    """Questions waiting for the person, read-only."""
    p = _project(project)
    items = [{"id": q["ref"], "claim": q["claim"], "check": q["check"], "state": q["state"],
              "question": q["question"], "context": q["context"], "minutes": q["minutes"]} for q in p.inbox()]
    if items:
        step = (f"{len(items)} question{'s' * (len(items) > 1)} wait for the person. If one points at something "
                "you can fix, fix it and run `cribrate run`. Show the rest to the person as printed; do not "
                "suggest answers.")
    else:
        step = "No questions are waiting."
    return envelope("questions", {"project": p.config.get("project", p.root.name), "root": _slash(p.root),
                                  "questions": items}, next_step=step)


TOOLS: dict[str, dict] = {
    "scan_report": {
        "title": "Scan a report for untraced numbers",
        "description": "Find result-like numbers in a Markdown or LaTeX report and match each to a value in "
                       "the result "
                       "files under `against`. Returns your to-do list: numbers with no source, stale, near or "
                       "ambiguous. Run it on your own reports before handing them in. Writes nothing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": PROJECT_ARG,
                "report": {"type": "string", "description": "Path of the report, relative to the project."},
                "against": {"type": "array", "items": {"type": "string"},
                            "description": "Folders or files holding the results, relative to the project."},
                "exclude": {"type": "array", "items": {"type": "string"},
                            "description": "Globs of result paths to leave out, relative to each `against` entry "
                                           "(case-sensitive; ** spans folders, e.g. \"**/fplll-strategies\"). "
                                           "Excluded files are counted under `skipped`."},
                "all": {"type": "boolean", "description": "Show every number, not only result-like ones.",
                        "default": False},
            },
            "required": ["report", "against"],
        },
        "handler": tool_scan_report,
    },
    "get_status": {
        "title": "Status of the project or a claim",
        "description": "Where each claim of the project stands: its checks, what it still needs, questions "
                       "waiting. Read-only.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": PROJECT_ARG,
                "claim": {"type": "string", "description": "One claim id; omit for every claim."},
                "job": {"type": "string", "description": "A job id (jobs arrive in a later version)."},
            },
        },
        "handler": tool_get_status,
    },
    "list_questions": {
        "title": "Questions waiting for the person",
        "description": "Questions only the person can decide, so you can fix what they point at first. "
                       "Read-only: you cannot answer them, and must not suggest answers.",
        "inputSchema": {"type": "object", "properties": {"project": PROJECT_ARG}},
        "handler": tool_list_questions,
    },
}


def tool_list() -> list[dict]:
    """The tools as MCP describes them (camelCase keys), in a fixed order."""
    return [{"name": name, "title": t["title"], "description": t["description"], "inputSchema": t["inputSchema"],
             "outputSchema": ENVELOPE_SCHEMA, "annotations": {"title": t["title"], **READ_ONLY}}
            for name, t in TOOLS.items()]


def needs_roots(arguments: Mapping[str, Any] | None, env: Mapping[str, str] | None = None) -> bool:
    """True when only the client's roots could name the project for this call."""
    env = os.environ if env is None else env
    return not (arguments or {}).get("project") and not env.get(ENV_PROJECT)


def call_tool(name: str, arguments: Mapping[str, Any] | None = None, *, roots: list[str] | None = None,
              env: Mapping[str, str] | None = None) -> dict:
    """Run one tool and return its envelope.  Never raises: every failure is
    an envelope with `ok: false` and a stable error code."""
    args = dict(arguments or {})
    try:
        if name not in TOOLS:
            raise ProtocolError("E_UNKNOWN_TOOL", f"No tool `{name}`. The tools are: {', '.join(TOOLS)}.",
                                "Use one of the listed tools. Answering, signing and accepting are the "
                                "person's steps and have no tool.")
        project = args.pop("project", None)
        if project is not None and not isinstance(project, str):
            raise ProtocolError("E_USAGE", "`project` must be a path.", "Pass the project folder as a string.")
        root = resolve_project(project, env=env, roots=roots)
        return TOOLS[name]["handler"](root, args)
    except ProtocolError as e:
        return error_envelope(e)
    except Exception as e:                               # an internal failure is reported, never a verdict
        log.exception("tool %s failed", name)
        return error_envelope(ProtocolError("E_INTERNAL", f"{type(e).__name__}: {e}",
                                            "Tell the person; this is a fault in cribrate, not in the work."))


# ----------------------------------- SDK ----------------------------------

def build_server():
    """The MCP server object (official SDK, low-level `Server`, version 2)."""
    import anyio
    from mcp import types
    from mcp.server.lowlevel import Server

    async def on_list_tools(ctx, params):
        return types.ListToolsResult(tools=[types.Tool.model_validate(t) for t in tool_list()])

    async def on_call_tool(ctx, params):
        arguments = params.arguments or {}
        roots = await client_roots(ctx) if needs_roots(arguments) else None
        env = await anyio.to_thread.run_sync(lambda: call_tool(params.name, arguments, roots=roots))
        return types.CallToolResult(content=[types.TextContent(text=dumps(env))], structured_content=env,
                                    is_error=not env["ok"])

    return Server("cribrate", version=__version__, instructions=INSTRUCTIONS,
                  on_list_tools=on_list_tools, on_call_tool=on_call_tool)


async def client_roots(ctx) -> list[str]:
    """Root URIs the client declared, or [] when it declares none or cannot say."""
    from mcp import types
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")              # roots are deprecated from MCP 2026-07-28 on
            if not ctx.session.check_client_capability(types.ClientCapabilities(roots=types.RootsCapability())):
                return []
            result = await ctx.session.list_roots()
        return [str(r.uri) for r in result.roots]
    except Exception as e:                               # a client without roots is normal, not an error
        log.debug("no roots from the client: %s", e)
        return []


class _Wire:
    """Claims stdin and stdout for the protocol, LF-framed UTF-8 on every platform.

    While serving, file descriptor 1 points at stderr and 0 at the null
    device, so a stray `print` or a child process cannot corrupt the
    protocol stream or eat its input; `sys.stdout` is stderr too.  Restored
    on exit.
    """

    def __enter__(self):
        sys.stdout.flush()
        self.saved_in, self.saved_out = os.dup(0), os.dup(1)
        self.stdin = open(os.dup(0), "r", encoding="utf-8", errors="replace", newline=None)
        self.stdout = open(os.dup(1), "w", encoding="utf-8", newline="\n")
        devnull = os.open(os.devnull, os.O_RDONLY)
        os.dup2(devnull, 0)
        os.close(devnull)
        os.dup2(2, 1)
        self._rebind()
        self.py_stdout, sys.stdout = sys.stdout, sys.stderr
        return self

    def __exit__(self, *exc):
        sys.stdout = self.py_stdout
        for f in (self.stdin, self.stdout):
            try:
                f.close()
            except OSError:
                pass
        os.dup2(self.saved_in, 0)
        os.dup2(self.saved_out, 1)
        os.close(self.saved_in)
        os.close(self.saved_out)
        self._rebind()

    @staticmethod
    def _rebind():
        if sys.platform == "win32":                      # children inherit the Win32 handles, not the fds
            try:
                from mcp.os.win32.utilities import rebind_std_handle_to_fd
                rebind_std_handle_to_fd(0)
                rebind_std_handle_to_fd(1)
            except Exception as e:
                log.debug("could not rebind the Windows standard handles: %s", e)


DRAIN_SECONDS = 120          # how long, after stdin ends, replies to requests already sent may take


def _ids(line: str, *, requests: bool) -> list:
    """The JSON-RPC ids in one line: of requests (with `method`) or of replies (without)."""
    try:
        data = json.loads(line)
    except ValueError:
        return []
    items = data if isinstance(data, list) else [data]
    return [m["id"] for m in items if isinstance(m, dict) and m.get("id") is not None
            and isinstance(m["id"], (int, str)) and ("method" in m) == requests]


class _Draining:
    """The protocol streams, holding stdin's end back until every request
    already read has been answered (or `DRAIN_SECONDS` pass).

    The SDK stops serving at stdin's end; a scripted client that writes its
    requests and closes stdin would otherwise get no reply to a tool call
    still running.
    """

    def __init__(self, stdin, stdout):
        import anyio
        self._in, self._out = anyio.wrap_file(stdin), anyio.wrap_file(stdout)
        self.pending: set = set()
        self._written: list = []
        self._changed = anyio.Event()

    def __aiter__(self):
        return self._lines()

    async def _lines(self):
        import anyio
        async for line in self._in:
            self.pending.update(_ids(line, requests=True))
            yield line
        with anyio.move_on_after(DRAIN_SECONDS):
            while self.pending:
                await self._changed.wait()
                self._changed = anyio.Event()
        if self.pending:
            log.warning("stdin closed; %d request(s) left unanswered", len(self.pending))

    async def write(self, text: str):
        self._written.extend(_ids(text, requests=False))
        return await self._out.write(text)

    async def flush(self):
        await self._out.flush()
        if self._written:
            self.pending.difference_update(self._written)
            self._written.clear()
            self._changed.set()


async def _serve() -> None:
    from mcp.server.stdio import stdio_server
    server = build_server()
    with _Wire() as wire:
        streams = _Draining(wire.stdin, wire.stdout)
        async with stdio_server(streams, streams) as (read, write):
            await server.run(read, write, server.create_initialization_options())


def serve() -> int:
    """Run the stdio server until the client closes the connection."""
    import anyio
    logging.basicConfig(stream=sys.stderr, level=os.environ.get("CRIBRATE_LOG", "WARNING").upper(),
                        format="cribrate mcp: %(levelname)s %(message)s")
    anyio.run(_serve)
    return 0


def sdk_available() -> bool:
    """True when the optional `mcp` SDK (version 2 API) can be imported."""
    try:
        from mcp.server.lowlevel import Server  # noqa: F401
        import inspect
        return "on_call_tool" in inspect.signature(Server.__init__).parameters
    except Exception:
        return False


MISSING_SDK = ('The MCP server needs the optional MCP SDK. Install it with:  pip install "cribrate[mcp]"  '
               '(or: uv tool install "cribrate[mcp]").')


assert not [n for n in TOOLS for v in HUMAN_VERBS if v in n], "a tool name names a human step"
