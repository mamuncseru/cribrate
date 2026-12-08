# Scan in CI

`scan` exits 1 when any number is flagged, so it is a CI gate as it stands.
`cribrate check` is the gate for claims: it exits 1 when a claim fails or a
public claim is unsigned.

## GitHub Actions

```yaml title=".github/workflows/numbers.yml"
name: numbers
on: [pull_request]
jobs:
  scan:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
        with:
          fetch-depth: 0            # git-order checks need the full history
      - uses: actions/setup-python@v6
        with:
          python-version: "3.12"
      - run: python -m pip install "git+https://github.com/mamuncseru/cribrate"
      - name: Every number in the report has a source
        run: cribrate scan reports/results.md --against results/
      - name: Every public claim passes and is signed
        run: cribrate check
```

`cribrate check --strict` also exits 3 while questions are waiting.

## Machine-readable output

`--json` prints one JSON object: `report`, `against`, `counts`, and
`numbers`, each with its line, column, sentence, status, candidates, a
one-line note and warnings. This is how to list just the flagged numbers:

```console
$ cribrate scan report.md --against runs/ --json \
    | python -c "import json,sys; [print(n['line'], n['text'], n['status']) for n in json.load(sys.stdin)['numbers'] if n['status'] not in ('MATCH','CONTEXT')]"
```

??? example "The full --json output for the demo"

    ```json
    --8<-- "_transcripts/scan-demo-json.txt"
    ```

!!! tip "Hand it to the agent"

    The text output ends with the command to give the list to the agent
    that wrote the report. With the MCP server, the assistant calls
    `scan_report` itself, and gets back the same counts and a one-line
    next step ([The MCP tools](../assistants/mcp.md)).
