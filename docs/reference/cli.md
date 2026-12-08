# CLI reference

Generated from `--help` by `tools/docs_transcripts.py`; the one-line
summaries are those of `cribrate --help` (which does not list `mcp`). Every command also takes
`--plain` (no colour). For what the commands print, see the
[guides](../guides/index.md) and [Your first 10 minutes](../get-started/first-10-minutes.md).

```console
--8<-- "_transcripts/help.txt"
```

## Every day

### cribrate status

Where each claim stands (also what `cribrate` alone shows).

```console
--8<-- "_transcripts/help-status.txt"
```

### cribrate run

Run every check whose content changed.

```console
--8<-- "_transcripts/help-run.txt"
```

### cribrate next

Answer the waiting questions, one per screen.

```console
--8<-- "_transcripts/help-next.txt"
```

### cribrate brief

The one page to read before signing.

```console
--8<-- "_transcripts/help-brief.txt"
```

### cribrate sign

Sign a claim under your name.

```console
--8<-- "_transcripts/help-sign.txt"
```

### cribrate scan

Check a report's numbers against run outputs (no setup needed).

```console
--8<-- "_transcripts/help-scan.txt"
```

## Setting up

### cribrate init

Start using cribrate in this folder.

```console
--8<-- "_transcripts/help-init.txt"
```

### cribrate new

Create a claim file.

```console
--8<-- "_transcripts/help-new.txt"
```

### cribrate lint

Check the claim files without running anything.

```console
--8<-- "_transcripts/help-lint.txt"
```

### cribrate identity

Your name and signing key.

```console
--8<-- "_transcripts/help-identity.txt"
```

### cribrate agents

Instructions for AI assistants working in this project.

```console
--8<-- "_transcripts/help-agents.txt"
```

### cribrate words

What the terms mean.

```console
--8<-- "_transcripts/help-words.txt"
```

## For scripts and readers

### cribrate inbox

List the waiting questions.

```console
--8<-- "_transcripts/help-inbox.txt"
```

### cribrate answer

Answer one question.

```console
--8<-- "_transcripts/help-answer.txt"
```

### cribrate verify

Check a record offline, without running anything.

```console
--8<-- "_transcripts/help-verify.txt"
```

### cribrate check

Exit 1 if a claim fails or a public claim is unsigned (for CI).

```console
--8<-- "_transcripts/help-check.txt"
```

### cribrate report

The evidence table for all claims, in Markdown.

```console
--8<-- "_transcripts/help-report.txt"
```

### cribrate audit

Draw a signed claim for a full manual audit, or record its outcome.

```console
--8<-- "_transcripts/help-audit.txt"
```

### cribrate mcp

The MCP server for AI assistants (extra `cribrate[mcp]`).

```console
--8<-- "_transcripts/help-mcp.txt"
```
