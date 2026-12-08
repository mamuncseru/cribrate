# Exit and error codes

## Exit status

The same for every command:

| Exit | Meaning |
|---|---|
| 0 | fine |
| 1 | a claim fails (or, for `scan`, a number is flagged; for `check`, a public claim is unsigned) |
| 2 | wrong usage or configuration, or a check could not be run (an ERROR is not a verdict) |
| 3 | questions are waiting (only with `cribrate check --strict`) |

Some shells and wrappers mangle exit codes. Scripts that read `--json`
should prefer the envelope's `ok` and `errors`.

## The JSON envelope

`--json` on `status`, `inbox`, `brief`, `verify` and `check`, and every
reply of the [MCP server](mcp-tools.md), have the same outer shape:

```json
{
  "cribrate": "2.0",
  "version": "0.2.0.dev0",
  "kind": "status",
  "ok": true,
  "data": {},
  "errors": [{"code": "E_PROJECT_UNRESOLVED", "message": "..."}],
  "next": "one plain-English line: what to do now"
}
```

`cribrate` is the protocol version, not the package version; `ok` is true
exactly when `errors` is empty. `cribrate scan --json` prints the scan
result itself (`report`, `against`, `counts`, `numbers`); the MCP tool
`scan_report` wraps the same result in the envelope.

## Error codes

Stable strings: their meaning never changes once released, and codes are
added, never renamed. As defined in `src/cribrate/protocol.py`:

```text
--8<-- "_transcripts/error-codes.txt"
```
