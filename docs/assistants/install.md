# Connect your assistant

Install cribrate with the `mcp` extra first
([Install](../get-started/index.md#optional-extras)).

## Claude Code and Codex: `agents install`

`cribrate agents install` registers the MCP server and installs the
instructions at **user level**, for every project. It is a dry run unless
you add `--yes`: it prints exactly what it would change, as a diff.

```console
--8<-- "_transcripts/agents-install-dry.txt"
```

```console
$ cribrate agents install --for claude,codex --yes
```

Existing settings files are merged, never overwritten, and backed up
first. The server command is pinned to the cribrate you ran it with (an
absolute path), so an assistant does not pick up another installation
from `PATH`. `--launcher uvx` writes a pinned `uvx --from
cribrate[mcp]==VERSION cribrate mcp` instead.

## Everything else: `agents print`

For Cursor, Antigravity, Gemini, Copilot or any other MCP client,
`agents print` prints the configuration and the instructions to paste:

```console
--8<-- "_transcripts/agents-print-cursor.txt"
```

`--for` takes `cursor`, `antigravity`, `gemini`, `copilot` or `generic`.

## One project only: `agents --write`

To put the rules into a project's own instruction file instead:

```console
$ cribrate agents --write AGENTS.md      # or CLAUDE.md
```

It writes the section between `<!-- cribrate:begin -->` and
`<!-- cribrate:end -->` markers, so running it again replaces the section
and leaves the rest of the file alone.

=== "Linux"

    Settings go to `~/.claude.json`, `~/.claude/`, `~/.codex/` (or
    `$CODEX_HOME`).

=== "macOS"

    Settings go to `~/.claude.json`, `~/.claude/`, `~/.codex/` (or
    `$CODEX_HOME`).

=== "Windows"

    Settings go under `%USERPROFILE%`: `.claude.json`, `.claude\`,
    `.codex\` (or `%CODEX_HOME%`). The server command is `cribrate.exe`,
    because some clients do not resolve shims.
