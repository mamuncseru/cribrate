---
title: cribrate
hide:
  - navigation
  - toc
---

<div class="cr-hero" markdown>

# cribrate

<p class="cr-tagline">Machines check. A person decides what is left, and signs.</p>

<p>Your AI assistant drafted the report, ran the experiments and wrote the
proof. You are the one who signs it. cribrate finds the dull errors by
machine (the number that is not in the log, the figure from an old run,
the quotation that is not in the abstract) so your hours go where only an
expert can help.</p>

<p class="cr-define">cribrate (verb, rare): to sift.</p>

[Get started](get-started/index.md){ .md-button .md-button--primary }
[Your first 10 minutes](get-started/first-10-minutes.md){ .md-button }
[GitHub](https://github.com/mamuncseru/cribrate){ .md-button }

</div>

<div class="cr-split" markdown>
<div class="cr-ai" markdown>
**AI prepares**
Writes the tests, the Lean witness, the second implementation, the
quotation. Fixes what the checks find. Never gives a verdict.
</div>
<div class="cr-machine" markdown>
**Machines decide**
A proof kernel, an exit status, a recomputed number, a commit graph, a
registry lookup. Each check is perturbed to show it could have failed.
</div>
<div class="cr-human" markdown>
**You decide what is left**
One question per screen, with the lines at issue. Readings of exactly
the text that needs a person. A one-page brief, and your signature.
</div>
</div>

## Three ways in

<div class="grid cards" markdown>

-   :material-magnify-scan:{ .lg .middle } **Scan a report in 30 seconds**

    ---

    No setup, nothing written. Every result-like number in a Markdown
    report is looked up in the run outputs: sourced, ambiguous, stale,
    nearly right, or with no source at all.

    ```console
    $ cribrate scan report.md --against runs/
    ```

    [:octicons-arrow-right-24: Scan](scan/index.md)

-   :material-file-sign:{ .lg .middle } **Claims, questions, a signature**

    ---

    Write what you claim and which checks establish it. Machines run them;
    what they cannot decide becomes a short question for you; you read a
    brief and sign it, bound to the exact content.

    [:octicons-arrow-right-24: Your first 10 minutes](get-started/first-10-minutes.md)

-   :material-robot-outline:{ .lg .middle } **With your AI assistant**

    ---

    An MCP server and instructions for Claude Code, Codex, Cursor,
    Gemini, Copilot and others. Assistants check and fix their own work;
    there is no tool that answers or signs for you.

    [:octicons-arrow-right-24: With AI assistants](assistants/index.md)

</div>

## How one claim moves

```mermaid
flowchart LR
    A["Claim file<br/>what you claim, and which checks establish it"] --> B{"cribrate run<br/>machines decide"}
    B -- PASS --> D["Brief<br/>what machines established, what you decided, what nothing established"]
    B -- "COULD NOT FAIL / FAIL" --> F["Fix the work, or strengthen the check<br/>the assistant can do this"]
    F --> B
    B -- ASK --> Q["Questions and readings<br/>only for you"]
    Q --> D
    D --> S["Your signature<br/>lapses when the content changes"]
    S --> V["cribrate verify<br/>a reader checks offline, runs nothing"]
```

## What it will not do

!!! limit "Limit"

    cribrate never asks a model whether the work is right, and has no score.
    A MATCH from `scan` shows that a number exists in a file, not that it came
    from the right run. A kernel checks the statement it was given, not the
    one in your paper; that is why the statement reading exists. A signature
    shows who signed, not how carefully. [Method and limits](method.md) says
    exactly where the method stops.

## A real case study, in progress

The site follows the verification of a real piece of AI-assisted research,
CRT-DQI (a quantum algorithm with a Lean-checked core, numerical attacks and
a paper), from cutting a standalone repository to the owner's signature.
Chapters are written from the real run as it happens; nothing on them is
invented ahead of the run. [Read the case study](case-study/index.md).

<p class="cr-meta">cribrate is pre-1.0, MIT licensed, Python 3.10+, and has
so far been used by its author on one machine (Linux). Every terminal
output on this site is produced from the real CLI by
<code>tools/docs_transcripts.py</code> and checked in CI.</p>
