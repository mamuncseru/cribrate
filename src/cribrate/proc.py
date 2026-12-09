"""The one place where cribrate starts child processes.

Every check that runs project code goes through `run`.  It works the same
way on Linux, macOS and Windows:

* **argv, not shell lines.**  `command_argv` turns what a claim file says
  (`run:` as a list, or as a string with an explicit `shell:`) into an argv
  list.  `shell=True` is never used.  argv[0] is resolved with
  the child's PATH (`shutil.which` on POSIX; on Windows a lookup that
  applies PATHEXT and never searches cribrate's own working directory),
  and a missing program gives exit status 127, as a shell would.
* **Backward compatibility.**  A `run:` string without `shell:` is what
  cribrate 0.1 wrote; it still runs as `bash -c "<setup>\\n<run>"`.  On
  Windows that needs a `bash` on PATH; the error says what to write instead.
* **Timeouts kill the whole tree.**  On POSIX the child leads a new session
  and its process group is killed.  On Windows the child is put in a Job
  Object with KILL_ON_JOB_CLOSE (through ctypes, no extra dependency); if
  that is not available, `taskkill /T /F` is the fallback.
* **A scrubbed environment.**  Credentials and agent sockets are removed;
  on Windows the variables without which child programs fail (SYSTEMROOT,
  COMSPEC, PATHEXT, TEMP, ...) are always kept.
* **UTF-8 output.**  Output is read as bytes and decoded as UTF-8 (invalid
  bytes replaced), with line endings normalised to LF, so results do not
  depend on the console code page.
"""

from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

WINDOWS = os.name == "nt"
SHELLS = ("bash", "sh", "pwsh", "cmd")
NOT_FOUND = 127
TIMED_OUT = 124

# Variables removed from every child's environment: anything that looks like a credential, and agent sockets.
SECRET = re.compile(r"TOKEN|SECRET|PASSWORD|PASSWD|API_?KEY|CREDENTIAL|^AWS_|^GH_|^SSH_AUTH_SOCK$|^SSH_AGENT_PID$", re.I)
# Kept on Windows whatever else is removed: child Python and many tools fail without them.
WINDOWS_KEEP = ("SYSTEMROOT", "COMSPEC", "PATHEXT", "TEMP", "TMP", "USERPROFILE", "LOCALAPPDATA", "APPDATA")
# Characters that cmd.exe interprets inside the arguments of a .bat or .cmd file (the BatBadBut class of bugs).
_CMD_META = re.compile(r'[%!^&|<>()"\r\n]')


class ProcError(Exception):
    """A command that cannot be run as written (a usage error, not a check verdict)."""


@dataclass
class Result:
    """What a child process did.  Attribute names follow subprocess.CompletedProcess."""
    args: list[str]
    returncode: int
    stdout: str = ""
    stderr: str = ""
    timed_out: bool = False


@dataclass
class Command:
    """An argv ready to run.  `cmdline` is set only for `shell: cmd`, whose
    script must reach cmd.exe verbatim rather than through argv quoting."""
    argv: list[str]
    cmdline: str | None = None
    notes: list[str] = field(default_factory=list)


# --------------------------------- argv ---------------------------------

def command_argv(run, *, shell: str | None = None, setup: str | None = None,
                 launcher: list[str] | None = None) -> Command:
    """The argv for a `run:` value.

    run       a list of strings (an argv) or a string (a script).
    shell     bash | sh | pwsh | cmd: how a string is run.  None with a
              string means the 0.1 behaviour: `bash -c`.
    setup     the project's `setup:` shell lines, prepended to a bash or sh
              script.  They cannot apply to an argv list or to pwsh/cmd;
              use `launcher:` there.
    launcher  an argv prefix from the project (["uv", "run"], ["conda",
              "run", "-n", "env"], ...), put before whatever runs.
    """
    prefix = [str(a) for a in (launcher or [])]
    if shell is not None and shell not in SHELLS:
        raise ProcError(f"`shell: {shell}` is not supported; use one of {', '.join(SHELLS)}")
    if isinstance(run, (list, tuple)):
        if not run or not all(isinstance(a, (str, int)) for a in run):
            raise ProcError("`run:` as a list must be a non-empty list of strings")
        if shell is not None:
            raise ProcError("`shell:` applies only when `run:` is a string; a list is run as it stands")
        if setup:
            raise ProcError("the project's `setup:` lines need a shell, so they cannot apply to a `run:` list; "
                            "put the environment in `launcher:` (for example [\"uv\", \"run\"]) instead")
        return Command(prefix + [str(a) for a in run])
    if not isinstance(run, str) or not run.strip():
        raise ProcError("`run:` must be a command line or a list of arguments")
    if shell in (None, "bash", "sh"):
        script = f"{setup}\n{run}" if setup else run
        return Command(prefix + [shell or "bash", "-c", script])
    if setup:
        raise ProcError(f"the project's `setup:` lines are shell lines for bash; with `shell: {shell}` "
                        "use `launcher:` in cribrate.yml instead")
    if shell == "pwsh":
        return Command(prefix + ["pwsh", "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", run])
    if not WINDOWS:
        raise ProcError("`shell: cmd` is only available on Windows")
    comspec = os.environ.get("COMSPEC") or "cmd.exe"
    if prefix:
        raise ProcError("`launcher:` cannot be combined with `shell: cmd`; write `run:` as a list instead")
    return Command([comspec, "/d", "/s", "/c", run], cmdline=f'"{comspec}" /d /s /c "{run}"')


def substitute(run, mapping: dict[str, str]):
    """`run` (string or list) with each `{name}` replaced, element by element for a list."""
    def sub(s: str) -> str:
        for k, v in mapping.items():
            s = s.replace("{" + k + "}", v)
        return s
    return [sub(str(a)) for a in run] if isinstance(run, (list, tuple)) else sub(run)


def describe(run) -> str:
    """`run` as one line for messages."""
    if isinstance(run, (list, tuple)):
        return " ".join(a if a and not re.search(r"\s|[\"']", a) else repr(a) for a in map(str, run))
    return str(run)


_DEFAULT_PATHEXT = ".COM;.EXE;.BAT;.CMD"


def _env_get(env: dict[str, str], name: str) -> str | None:
    """`env[name]`, compared without case on Windows as Windows does."""
    if WINDOWS:
        return next((v for k, v in env.items() if k.upper() == name), None)
    return env.get(name)


def _windows_program(base: Path, pathext: list[str]) -> str | None:
    """The file `base` names on Windows: `base` itself when its extension
    is in PATHEXT, otherwise `base` + each PATHEXT extension in turn."""
    exts = [e for e in pathext if e]
    names = [str(base)] if base.suffix.upper() in {e.upper() for e in exts} else []
    names += [str(base) + e for e in exts]
    return next((n for n in names if Path(n).is_file()), None)


def resolve(argv0: str, cwd: Path, env: dict[str, str]) -> str | None:
    """The program argv[0] names, or None.  A bare name is looked up on the
    child's PATH (with PATHEXT on Windows); a name with a directory part is
    taken relative to the child's working directory on every platform.

    On Windows the lookup is done here rather than by `shutil.which`, which
    searches cribrate's own working directory first (so a `git.bat`
    committed to a project would run in place of git) and, before Python
    3.12, applies no PATHEXT to a name with a directory part.  Only
    absolute PATH entries are searched."""
    has_dir = os.sep in argv0 or "/" in argv0 or (os.altsep and os.altsep in argv0)
    if WINDOWS:
        pathext = (_env_get(env, "PATHEXT") or os.environ.get("PATHEXT") or _DEFAULT_PATHEXT).split(";")
        if has_dir:
            p = Path(argv0)
            return _windows_program(p if p.is_absolute() else Path(cwd) / p, pathext)
        for entry in (_env_get(env, "PATH") or "").split(";"):
            entry = entry.strip().strip('"')
            if not entry or not Path(entry).is_absolute():
                continue
            hit = _windows_program(Path(entry) / argv0, pathext)
            if hit:
                return hit
        return None
    if has_dir:
        p = Path(argv0)
        candidate = p if p.is_absolute() else Path(cwd) / p
        return shutil.which(str(candidate))
    return shutil.which(argv0, path=env.get("PATH"))


def _taskkill() -> str | None:
    """taskkill.exe from the Windows system folder, never from a search path."""
    root = os.environ.get("SystemRoot") or os.environ.get("SYSTEMROOT") or r"C:\Windows"
    exe = Path(root) / "System32" / "taskkill.exe"
    return str(exe) if exe.is_file() else None


# ------------------------------ environment ------------------------------

def child_env(environ: dict[str, str] | None = None, *, windows: bool | None = None,
              changes: dict | None = None) -> dict[str, str]:
    """The environment for project commands: `environ` (default os.environ)
    without credentials or agent sockets, without bytecode writing (a
    one-character variant written within the same second would otherwise be
    masked by a stale .pyc), and with UTF-8 stdio for child Pythons.  On
    Windows the variables in WINDOWS_KEEP are always kept, matched without
    regard to case as Windows does.

    `changes` is a claim file's `env:`: each name set to its value, or
    removed when the value is None.  They are applied last, as written."""
    environ = dict(os.environ if environ is None else environ)
    windows = WINDOWS if windows is None else windows
    keep = set(WINDOWS_KEEP) if windows else set()
    env = {k: v for k, v in environ.items() if (k.upper() in keep) or not SECRET.search(k)}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.setdefault("PYTHONIOENCODING", "utf-8")
    for name, value in (changes or {}).items():
        same = [k for k in env if (k.upper() == name.upper() if windows else k == name)]
        for k in same:
            del env[k]
        if value is not None:
            env[name] = value if isinstance(value, str) else json_scalar(value)
    return env


def json_scalar(value) -> str:
    """A YAML scalar as an environment value: true/false as YAML writes them, numbers as written."""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def env_get(env: dict[str, str], name: str) -> str | None:
    """`env[name]`, compared without case on Windows as Windows does."""
    return _env_get(env, name)


def through_launcher(env: dict[str, str], launcher: list[str] | None) -> dict[str, str]:
    """The environment a command gets when `launcher` is the POSIX `env`
    program (`[env, -u, PYTHONPATH, OMP_NUM_THREADS=2]`): its -i, -u NAME
    and NAME=VALUE arguments applied.  Any other launcher is taken to pass
    the environment on unchanged; what it does is not known here."""
    if not launcher or Path(str(launcher[0])).name not in ("env", "env.exe"):
        return env
    env, args = dict(env), [str(a) for a in launcher[1:]]
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("-i", "--ignore-environment", "-"):
            env = {}
        elif a in ("-u", "--unset") and i + 1 < len(args):
            env.pop(args[i + 1], None)
            i += 1
        elif a.startswith("--unset="):
            env.pop(a.split("=", 1)[1], None)
        elif a.startswith("-u") and len(a) > 2:
            env.pop(a[2:], None)
        elif a == "--":
            pass
        elif "=" in a and not a.startswith("-"):
            k, v = a.split("=", 1)
            env[k] = v
        else:
            break                                       # the program env runs
        i += 1
    return env


# ------------------------------ process trees ------------------------------

class _Job:
    """A Windows Job Object that kills every process in it when closed."""

    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self.ctypes = ctypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateJobObjectW.restype = wintypes.HANDLE
        k32.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
        k32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD]
        k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        k32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        self.k32 = k32

        class BASIC(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                        ("SchedulingClass", wintypes.DWORD)]

        class IO(ctypes.Structure):
            _fields_ = [(n, ctypes.c_uint64) for n in ("ReadOperationCount", "WriteOperationCount",
                                                         "OtherOperationCount", "ReadTransferCount",
                                                         "WriteTransferCount", "OtherTransferCount")]

        class EXTENDED(ctypes.Structure):
            _fields_ = [("BasicLimitInformation", BASIC), ("IoInfo", IO),
                        ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                        ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

        self.handle = k32.CreateJobObjectW(None, None)
        if not self.handle:
            raise OSError(ctypes.get_last_error(), "CreateJobObject failed")
        info = EXTENDED()
        info.BasicLimitInformation.LimitFlags = 0x2000          # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not k32.SetInformationJobObject(self.handle, 9, ctypes.byref(info), ctypes.sizeof(info)):
            err = ctypes.get_last_error()
            self.close()
            raise OSError(err, "SetInformationJobObject failed")

    def assign(self, proc: subprocess.Popen) -> None:
        if not self.k32.AssignProcessToJobObject(self.handle, int(proc._handle)):   # noqa: SLF001
            raise OSError(self.ctypes.get_last_error(), "AssignProcessToJobObject failed")

    def kill(self) -> None:
        self.k32.TerminateJobObject(self.handle, 1)

    def close(self) -> None:
        if self.handle:
            self.k32.CloseHandle(self.handle)
            self.handle = None


def _kill_tree(proc: subprocess.Popen, job: _Job | None) -> None:
    if WINDOWS:
        # taskkill first, while the direct child is alive and its tree can be walked; it reaches a
        # grandchild started in the instant before the child joined the job.  Then the job.
        taskkill = _taskkill()
        if taskkill:
            subprocess.run([taskkill, "/T", "/F", "/PID", str(proc.pid)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if job is not None:
            job.kill()
        try:
            proc.kill()
        except OSError:
            pass
        return
    try:
        os.killpg(proc.pid, signal.SIGKILL)          # the whole group, not only the direct child
    except (ProcessLookupError, PermissionError):
        pass


def decode(data: bytes | None) -> str:
    """Child output as text: UTF-8 (invalid bytes replaced), newlines as LF."""
    text = (data or b"").decode("utf-8", errors="replace")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _batch_ok(program: str, args: list[str]) -> None:
    if WINDOWS and program.lower().endswith((".bat", ".cmd")):
        bad = [a for a in args if _CMD_META.search(a)]
        if bad:
            # TODO(v0.2b): quote per cmd.exe rules instead of refusing.
            raise ProcError(f"{Path(program).name} is a batch file, and cmd.exe would reinterpret the argument "
                            f"{bad[0]!r}; call the program it wraps (for example python.exe) directly")


def run(command: Command | list[str], *, cwd: Path, timeout: float | None = 600,
        env: dict[str, str] | None = None, stdin: bytes | None = None) -> Result:
    """Run `command` in `cwd` and wait at most `timeout` seconds.

    Never raises for the command's own behaviour: a missing program gives
    returncode 127, a timeout returncode 124 with `timed_out` set, after the
    whole process tree has been killed.  ProcError is raised only for a
    command that cannot be run as written."""
    if not isinstance(command, Command):
        command = Command([str(a) for a in command])
    argv = list(command.argv)
    env = child_env() if env is None else env
    cwd = Path(cwd)
    program = resolve(argv[0], cwd, env)
    if program is None:
        hint = ""
        if argv[0] == "bash" and WINDOWS:
            hint = (" (a `run:` string without `shell:` is run with bash, as in cribrate 0.1; write `run:` "
                    "as a list, or add `shell: pwsh` or `shell: cmd`)")
        return Result(argv, NOT_FOUND, "", f"{argv[0]}: command not found{hint}")
    _batch_ok(program, argv[1:])
    popen_args = command.cmdline if (WINDOWS and command.cmdline) else [program, *argv[1:]]
    kwargs: dict = dict(cwd=str(cwd), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                        stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL)
    if WINDOWS:
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True           # own process group, so the tree can be killed
    try:
        proc = subprocess.Popen(popen_args, **kwargs)
    except OSError as e:
        return Result(argv, 126 if isinstance(e, PermissionError) else NOT_FOUND, "", f"{argv[0]}: {e}")
    job = None
    if WINDOWS:
        try:
            job = _Job()
            job.assign(proc)
        except (OSError, AttributeError, ImportError):
            if job is not None:
                job.close()
            job = None
    try:
        try:
            out, err = proc.communicate(stdin, timeout=timeout)
            return Result(argv, proc.returncode, decode(out), decode(err))
        except subprocess.TimeoutExpired:
            _kill_tree(proc, job)
            try:
                out, err = proc.communicate(timeout=10)
            except subprocess.TimeoutExpired:          # something outside the tree holds the pipes open
                proc.kill()
                out, err = b"", b""
            return Result(argv, TIMED_OUT, decode(out), f"timed out after {timeout:g} s", timed_out=True)
    except BaseException:
        # Ctrl+C, SIGTERM turned into an exception, or any other error while waiting: the child leads
        # its own session on POSIX, so the terminal's signal never reached it.  Kill the tree here.
        # Even when the direct child has already exited, its group may still have members.
        _kill_tree(proc, job)
        try:
            proc.wait(timeout=5)
        except BaseException:                           # noqa: BLE001 - the original exception is re-raised
            pass
        raise
    finally:
        if job is not None:
            job.close()                                 # KILL_ON_JOB_CLOSE: nothing it started outlives it


# Settings that would make git run a program named in the repository's own
# config.  A repository (or an agent that can write .git/config) must not be
# able to run code through cribrate reading it, so each is switched off on the
# command line, which takes precedence over every config file.
GIT_SAFE = ("-c", "core.fsmonitor=", "-c", f"core.hooksPath={os.devnull}", "-c", "core.sshCommand=",
            "-c", "protocol.allow=never", "-c", "core.pager=cat",
            "-c", "credential.helper=", "--no-optional-locks")


def git(args: list[str], cwd: Path, timeout: float = 120) -> Result:
    """Run git with the caller's environment (git needs HOME and config),
    output decoded as UTF-8, with every repository-configured program
    (`GIT_SAFE`) switched off and no prompts."""
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    for key in ("GIT_EXTERNAL_DIFF", "GIT_PAGER", "GIT_SSH_COMMAND", "GIT_SSH", "GIT_ASKPASS"):
        env.pop(key, None)
    return run(["git", *GIT_SAFE, *args], cwd=cwd, timeout=timeout, env=env)

