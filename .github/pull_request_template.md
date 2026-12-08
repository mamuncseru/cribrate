## What this changes

<!-- One or two sentences. Link the issue: "Closes #123". -->

## Why

<!-- The problem it solves. For design changes, link the discussion. -->

## Checklist

- [ ] Tests added or updated for every behaviour this changes, including edge cases
- [ ] `python -m pytest -q` passes locally (OS: <!-- Windows / macOS / Linux -->)
- [ ] CI passes on Windows, macOS and Linux
- [ ] Cross-platform rules followed: `pathlib`, `encoding="utf-8"`, no `shell=True`, no POSIX-only modules without a Windows branch
- [ ] Documentation updated (README, `docs/`, docstrings) where users would notice
- [ ] A line added under "Unreleased" in `CHANGELOG.md`
- [ ] Every commit is signed off (`git commit -s`, see CONTRIBUTING.md)
- [ ] No model output is recorded as a verdict, an answer or a signature
- [ ] If an AI assistant wrote a substantial part, I say so below and have reviewed every line

## Notes for reviewers

<!-- Anything you are unsure about, or that needs a close look. -->
