# The MCP tools

`cribrate mcp` is an MCP server over stdio, built on the official MCP
Python SDK (`pip install "cribrate[mcp]"`). It has three tools, and all of
them only read.

| Tool | Gives the assistant |
|---|---|
| `scan_report` | the numbers in a report that have no source, are stale, near or ambiguous: its to-do list |
| `get_status` | where each claim stands, with machine-readable reasons |
| `list_questions` | the questions waiting for the person, so it can fix what they point at first |

The full descriptions and input schemas, as the server lists them, are in
the [reference](../reference/mcp-tools.md).

## Every call names its project

Assistants often start servers in the home folder, so the server never
uses its own working directory. The project is, in order:

1. the tool's `project` argument (an absolute path);
2. the `CRIBRATE_PROJECT` environment variable of the server;
3. the single root the client declared through MCP roots.

Otherwise the call is refused with `E_PROJECT_UNRESOLVED`.

## What comes back

Every reply is the same JSON envelope as `--json` on the command line:
`cribrate` (protocol version), `version`, `kind`, `ok`, `data`, `errors`
(stable codes, [listed here](../reference/exit-codes.md#error-codes)) and
`next`, one plain-English line saying what to do now. The `next` line is
written for an assistant: it tells it to fix what it can and to show the
rest to the person.

`scan_report` on the scan demo (counts and next step shown; `data` also
has every number):

```json
--8<-- "_transcripts/mcp-scan.txt"
```

`list_questions` on the claim demo after `cribrate run`:

```json
--8<-- "_transcripts/mcp-questions.txt"
```

!!! machine "Machine decides"

    The questions are returned as data, with no tool to answer them. The
    `next` line says: *do not suggest answers*.
