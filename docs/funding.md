# Funding

**No funding has been received.** cribrate is built and maintained
unpaid today. This page says why public and philanthropic funding is the
right fit, what money would pay for, and which kinds of funder the
project's survey identified. It is a plan, not an announcement.

## Why public and philanthropic funding

The project's own assessment (design-v2, section 11, "Value and
sustainability", and [landscape.md](design/landscape.md), section 7) is
that the most useful realistic future for cribrate is an **open standard
maintained by a community**, not a company:

- Its value lies in a method and an open record format that many
  producers of AI-assisted research (individual researchers, labs,
  AI-scientist systems) and many readers (journals, funders,
  reproducibility groups) can share. A format owned by one vendor is less
  likely to be trusted or adopted by the others.
- No journal, funder or regulator requires verification of AI-assisted
  research today, so there is no reliable market to sell into. That makes
  it a public good of the kind grants and philanthropy fund.
- There are precedents: the Center for Open Science (OSF), funded mostly
  by contributions, and the Lean FRO and Mathlib, which received $10M from
  a single donor in July 2025 for machine-checked mathematics
  (landscape.md, section 7.2).

This is scenario B in the design ("standard with a foundation"). The
design also judges that the most probable outcome is a smaller niche tool
(scenario A), and says so. Funding is sought to make the useful outcome
more likely, not on the assumption that it is certain.

## What money would pay for

In rough order of priority:

1. **Maintainer time.** At least one paid maintainer, so the project does
   not depend on one person's spare time, and time to review outside
   contributions promptly.
2. **Cross-platform reliability.** Windows and macOS testing and CI,
   including the parts that are hardest to get right on Windows (process
   trees, long paths, signing with OpenSSH, assistant configuration).
3. **The evaluation study** (design-v2, section 10): planted errors,
   timing of expert work, a retrospective corpus of real errors, and an
   arm that compares cribrate with an LLM verifier. The results would be
   published whatever they show.
4. **An independent security audit** of the record format, signatures and
   MCP server before 1.0.
5. **A second implementation of the spec** in another language, which the
   design requires before the format is frozen.
6. **Community.** Documentation, onboarding outside contributors, working
   with a first outside lab and a first journal or conference, and travel
   to present the method.

## Candidate funders

These are the types of funder, and the programmes, named in the project's
survey (landscape.md, sections 2, 4 and 7). **Each is to verify**: none
has been contacted, and eligibility, deadlines and fit have not been
checked.

| Type | Named in the survey | Status |
|---|---|---|
| Public science-infrastructure programmes | US DOE Genesis Mission platform-tools funding call | to verify |
| Philanthropy for research integrity and reproducibility | Arnold Ventures | to verify |
| Philanthropy for science and its infrastructure | Alfred P. Sloan Foundation | to verify |
| Donor-funded focused research organisations | The Lean FRO model (Renaissance Philanthropy) | to verify |
| Public research funders with reproducibility programmes | NIH; Horizon Europe | to verify |
| Funders of research publishing infrastructure | Jisc and UKRI (who support Octopus) | to verify |

Other funders of open-source research software exist and may fit better;
suggestions are welcome in an issue.

## How funds would be held

Funds will not be held by an individual. Before accepting significant
funding, the project will seek a neutral **fiscal host** such as NumFOCUS,
the Open Source Collective, or a university, so that money, the name and
project accounts belong to the project (see
[GOVERNANCE.md](../GOVERNANCE.md)). Spending would be decided by the
maintainers and reported publicly.

`.github/FUNDING.yml` exists only as a commented template. It will be
filled in once a fiscal host or sponsorship account is set up.

## Contact

To discuss funding, open an issue or start a discussion on the
repository. A dedicated contact will be listed here once the maintainers
have set one up.
