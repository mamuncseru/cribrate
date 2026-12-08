# Governance

This page says how cribrate is run today and how that is meant to change.
It will be revised as the project grows; changes to it follow the
decision process below.

## Current state

cribrate has **one maintainer**, the project's author (GitHub:
`mamuncseru`). The maintainer reviews and merges pull requests, decides
releases and makes design decisions. There is no steering group, no
foundation and no funding yet.

A single-maintainer project is fragile: if that person stops, the project
stops. The rest of this page is the written plan for not depending on one
person.

## Principles that do not change by vote

These define what cribrate is. A proposal that breaks one of them is a
proposal for a different project.

1. Machines run the checks; a deterministic tool gives every verdict.
2. AI may prepare a check but never gives a verdict, answers a question,
   or signs. No model output is recorded as evidence or as a person's
   decision.
3. The person who signs sees exactly what nothing established. No single
   score, badge or "verified" mark.
4. The record format is open and documented well enough that a third
   party can write a verifier from the spec alone.
5. The code stays under an OSI-approved open-source licence (MIT today).

## Roles

- **Contributor**: anyone who opens an issue, comments on a design,
  reviews or submits a change.
- **Committer**: may review and merge pull requests in an area they know
  (for example the MCP server, Windows support, or one check type).
- **Maintainer**: may merge anywhere, cut releases, and take part in
  decisions on the spec and the principles' interpretation.

### Becoming a committer or maintainer

Roles are earned by sustained, careful work, not by volume. As a guide:

- **Committer**: several merged, non-trivial pull requests over at least
  three months, good reviews of other people's work, and familiarity with
  the tests and cross-platform rules in [CONTRIBUTING.md](CONTRIBUTING.md).
- **Maintainer**: committer for at least six months, has worked on more
  than one area, has shown judgement on design questions, and agrees to
  the principles above.

Anyone may nominate someone, including themselves, in an issue. The
existing maintainers decide by the process below. Maintainers who are
inactive for twelve months become emeritus and can return on request.

Employer diversity matters: once there are three or more maintainers, no
single organisation should employ a majority of them.

## Making decisions

- **Day to day** (bug fixes, small features, docs): lazy consensus. A pull
  request approved by one maintainer or a committer for that area, with
  passing tests and no unresolved objection, may be merged.
- **Design changes**: an issue first, then a change to the design
  documents in [docs/design/](docs/design/). The decision and its reason
  are recorded in the document, marked **Decision**, as the design already
  does.
- **Disagreement**: maintainers try to reach consensus in the issue. If
  that fails after reasonable discussion, a simple majority of maintainers
  decides. While there is one maintainer, that maintainer decides and
  writes the reason down.

## Changing the record format and spec

The record format matters most to outside users: records signed today
must still be readable and checkable later. Changes to it, to the
canonical encoding and digest rules, or to the CLI and MCP output that
other tools rely on, follow an RFC-style process:

1. **Proposal.** An issue labelled `rfc` with the problem, the proposed
   change, compatibility impact, and test vectors where relevant.
2. **Discussion** for at least two weeks, so that people outside the core
   team can respond. Implementers of other verifiers are invited
   explicitly.
3. **Decision** by the maintainers, recorded in the issue and in the
   spec's change log.
4. **Versioning.** Each record carries a schema number. A change that an
   older reader cannot handle gets a new schema number; readers keep
   reading every earlier schema. Additions that older readers can safely
   ignore are recorded as a minor spec version.
5. **Freezing.** A schema is frozen only after a second implementation
   passes the conformance vectors (design-v2, section 4.1). After 1.0, a
   frozen schema is never changed, only superseded.

## Toward a steering group

Steps, in order, with the trigger for each:

1. **Now**: this document, a code of conduct, DCO sign-off, public design
   documents and roadmap.
2. **First outside committers**: when people outside the author's own work
   are contributing regularly.
3. **Second and third maintainers**: from among the committers. With
   three maintainers, decisions use the majority rule above.
4. **Steering group**: once there are at least three maintainers and an
   outside group uses cribrate on real work. It would hold the
   principles, approve spec changes and oversee funds, and should include
   at least one member who is a user, not a developer, of cribrate (for
   example from a reproducibility group or a journal).

## Funds, name and assets

The intention is that money, the name "cribrate" and project accounts are
held by the project, not by any person. Before accepting any significant
funding, the project will seek a **neutral fiscal host**, such as
NumFOCUS, the Open Source Collective, or a university, and move project
assets to it. Until then no funds are accepted. How money would be used is
in [docs/funding.md](docs/funding.md); spending decisions would be made by
the maintainers and published.

## Code of conduct

The [code of conduct](CODE_OF_CONDUCT.md) applies in all project spaces.
The maintainers enforce it.
