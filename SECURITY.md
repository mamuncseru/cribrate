# Security policy

cribrate makes claims about records and signatures, so a flaw that lets
someone forge or silently change them is a serious bug. Thank you for
reporting one privately.

## Reporting a vulnerability

Use GitHub's **private vulnerability reporting**: on the repository's
**Security** tab, choose **Report a vulnerability**. This reaches the
maintainers only. Please do **not** open a public issue, discussion or
pull request for a security problem.

Include, as far as you can:

- the cribrate version (`cribrate --version`), OS and Python version;
- what an attacker can do, and what they need first (for example, write
  access to the repository, or a process on the signer's machine);
- steps or a minimal repository that reproduces it.

The project has one maintainer today, so responses are best effort. The
aim is to acknowledge a report within seven days, agree on a fix and a
disclosure date with you, and credit you in the release notes unless you
prefer not to be named.

## Supported versions

cribrate is pre-1.0. Only the latest release and the `main` branch receive
security fixes.

## In scope

- **Signature forgery**: an answer or signature accepted by
  `cribrate verify` as made by a listed key when that key did not make it.
- **Record tampering**: a record that a signature covers being removed,
  altered or replaced without `verify` reporting it; two different
  contents with the same digest; a canonical encoding that differs between
  platforms so that a signature checks on one and not another.
- **Check bypasses**: a claim reported as established when the check that
  should establish it did not run, could not fail, or failed; a claim file
  that makes a check establish more than its type allows; a narrowing,
  skip or loosened threshold that is not shown on the brief.
- **Escaping an assistant's sandbox through MCP**: the MCP server
  (`cribrate mcp`, being built for v0.2a) letting an assistant answer,
  sign, accept or allow; edit or delete records; run commands that were
  not approved; or read or write outside the project it was given.
- **`verify` executing anything**: `cribrate verify` is meant to execute
  nothing from the repository it checks.

## Out of scope

These are stated limits, not vulnerabilities. They are described in the
threat model in [docs/records.md](docs/records.md) ("What is and is not
protected") and in design-v2, section 9.3:

- Software on the signer's own machine that uses a key stored in a file,
  changes content between reading and signing, or changes the tool.
- Anything when names are typed rather than signed with a key.
- One person enrolling under two names.
- Results, which are not signed: a reader who doubts them re-runs the
  checks.
- Running a repository you did not write: re-runs are not sandboxed. Run
  untrusted code only in a container you choose.
- Instructions in `AGENTS.md` or similar files being ignored by an
  assistant. They are advice, not a control.

If you are unsure whether something is in scope, report it privately
anyway.
