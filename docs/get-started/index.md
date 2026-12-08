# Install

cribrate needs **Python 3.10 or later**. Its only dependencies are PyYAML
and cryptography. It is not on PyPI yet, so you install it from the
repository. Pick your system once; every tab on the site follows your
choice.

=== "Linux"

    === "pipx"

        ```console
        $ python3 -m pip install --user pipx
        $ python3 -m pipx ensurepath
        $ pipx install git+https://github.com/mamuncseru/cribrate
        ```

    === "uv"

        ```console
        $ curl -LsSf https://astral.sh/uv/install.sh | sh
        $ uv tool install git+https://github.com/mamuncseru/cribrate
        ```

    === "pip"

        ```console
        $ git clone https://github.com/mamuncseru/cribrate
        $ cd cribrate
        $ python3 -m venv .venv
        $ . .venv/bin/activate
        $ python -m pip install -e ".[test]"
        ```

=== "macOS"

    === "pipx"

        ```console
        $ brew install pipx
        $ pipx ensurepath
        $ pipx install git+https://github.com/mamuncseru/cribrate
        ```

    === "uv"

        ```console
        $ curl -LsSf https://astral.sh/uv/install.sh | sh
        $ uv tool install git+https://github.com/mamuncseru/cribrate
        ```

    === "pip"

        ```console
        $ git clone https://github.com/mamuncseru/cribrate
        $ cd cribrate
        $ python3 -m venv .venv
        $ . .venv/bin/activate
        $ python -m pip install -e ".[test]"
        ```

=== "Windows"

    In PowerShell:

    === "pipx"

        ```powershell
        py -m pip install --user pipx
        py -m pipx ensurepath
        pipx install git+https://github.com/mamuncseru/cribrate
        ```

    === "uv"

        ```powershell
        powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
        uv tool install git+https://github.com/mamuncseru/cribrate
        ```

    === "pip"

        ```powershell
        git clone https://github.com/mamuncseru/cribrate
        cd cribrate
        py -m venv .venv
        .venv\Scripts\Activate.ps1
        python -m pip install -e ".[test]"
        ```

    !!! limit "Limit: Windows is not tested yet"

        The code is written for Windows (explicit UTF-8, argument lists,
        `PATHEXT`, Windows-safe paths) and CI is set up for it, but so far
        cribrate has only been run on Linux. A claim file's `run:` written
        as a **string** is run with `bash`, which on Windows means Git Bash;
        written as a **list** it needs no shell. The demo in
        [Your first 10 minutes](first-10-minutes.md) uses strings. Please
        [report](https://github.com/mamuncseru/cribrate/issues/new/choose)
        anything that breaks.

Check that it works:

```console
$ cribrate --version
```

## Optional extras

| Extra | What it adds | Install |
|---|---|---|
| `mcp` | `cribrate mcp`, the server AI assistants talk to | `pipx install "cribrate[mcp] @ git+https://github.com/mamuncseru/cribrate"` |
| `test` | pytest, to run cribrate's own tests | `python -m pip install -e ".[test]"` in a checkout |
| `docs` | MkDocs Material, to build this site | `python -m pip install -e ".[docs]"` in a checkout |

Lean checks need the Lean toolchain (`elan`, `lake`) on `PATH`; nothing
else in cribrate does.

## Where cribrate keeps things

- **In your project:** `cribrate.yml`, the claim files in
  `cribrate/claims/`, the records in `cribrate/records/` (commit these) and
  a cache in `.cribrate/` (do not commit; `cribrate init` adds it to
  `.gitignore`).
- **In your home folder:** your name and key path (`cribrate identity`),
  and the list of projects `cribrate inbox --all` looks at, under
  `~/.config/cribrate/` (or `$CRIBRATE_HOME`).

Next: [Your first 10 minutes](first-10-minutes.md).
