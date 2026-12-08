# With AI assistants

Most of the work cribrate checks was drafted by an assistant, and an
assistant is the best author of the checks themselves: the tests, the
witness, the second implementation, the number bindings. cribrate gives it
a way to check and fix its own work before you see it, and no way at all
to decide for you.

```mermaid
sequenceDiagram
    participant A as Assistant
    participant C as cribrate (MCP or CLI)
    participant Y as You
    A->>C: scan_report(report, against)
    C-->>A: 4 numbers flagged, and why
    A->>A: fix the numbers, write results/*.json
    A->>C: scan_report again
    C-->>A: nothing flagged
    A->>C: get_status, list_questions
    C-->>A: 2 questions wait for the person
    A->>Y: "Two questions are waiting; here they are, as printed."
    Y->>C: cribrate next (answers, timed, under your name)
    Y->>C: cribrate brief, cribrate sign
```

## What assistants may and must not do

=== "May"

    - write or extend checks in a claim file, and the tests, Lean
      witnesses, rule expressions, reference implementations and quotations
      they use;
    - run `scan`, `lint`, `run`, `status`, `inbox`, `brief CLAIM` and
      `verify`;
    - fix the work when a check fails.

=== "Must never"

    - run `answer`, `next`, `sign` or `audit --agree/--disagree`, or write
      files under `cribrate/records/` by any other means;
    - change a check, its options or a test so that a failing check passes;
    - edit `cribrate/signers`, or anyone's key or identity settings;
    - suggest the answer to a waiting question.

=== "Always"

    - run `cribrate lint` after editing a claim file;
    - tell the person about every option that narrows a check (`files`,
      `lines`, `max`, `tolerance`, `allow_axioms`, `cross: false`, `waive`,
      ...) with the reason;
    - show a waiting question as printed, not summarized.

These rules are what `cribrate agents` writes into an `AGENTS.md` or
`CLAUDE.md`, word for word:

??? example "The section `cribrate agents` prints"

    ```markdown
    --8<-- "_transcripts/agents-section.txt"
    ```

!!! machine "Machine decides"

    The MCP server has **no tool** that answers, signs, accepts, audits or
    waives anything; a test enforces that no tool name contains such a
    verb. Every tool in this version only reads.

!!! limit "Limit"

    Instructions are advice to a cooperative assistant, not a control. An
    assistant with a shell can run `cribrate answer` like any program, and
    software on your machine that can read your key file can sign with it.
    The controls are the checks, the content-bound records and, with a
    signers file, the signatures. That only you run `answer`, `next` and
    `sign` remains a rule of conduct.

## Pages in this section

- [Connect your assistant](install.md): `agents install` and `agents print`.
- [The MCP tools](mcp.md): what an assistant can call, and what it gets back.
- [A sample session](sample-session.md): one report, from draft to your signature.
