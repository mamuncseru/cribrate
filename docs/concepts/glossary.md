# Glossary

The vocabulary, exactly as `cribrate words` prints it:

```console
--8<-- "_transcripts/words.txt"
```

A few more terms used on this site:

MATCH, AMBIGUOUS, STALE, NEAR, NO SOURCE
:   The statuses `cribrate scan` gives a number. See [Scan](../scan/index.md).

precision warning
:   A MATCH that is likely by chance, because many artifact values round
    to the number as written. See [Precision warnings](../scan/precision.md).

mutant, variant
:   A copy of a code file with one token changed, run against the tests.
    See [command and mutation](../guides/command.md).

witness
:   A Lean theorem exhibiting a concrete object that satisfies all the
    hypotheses of the main theorem. It establishes the *assumptions* need.
    See [lean](../guides/lean.md).

registration
:   The file that fixes a decision rule before the results exist. See
    [git-order](../guides/git-order.md).

envelope
:   The JSON shape shared by every `--json` output and the MCP server. See
    [MCP tools](../reference/mcp-tools.md).
