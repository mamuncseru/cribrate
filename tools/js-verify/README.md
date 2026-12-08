# js-verify: a second implementation of the canonical encoding

`verify.mjs` implements `spec/canonical.md` (canonical JSON, artifact
digests, stored paths) in plain JavaScript, with no dependencies and no
code shared with the Python reference. It checks every vector in
`spec/vectors/` and exits with status 1 if any disagrees.

    node tools/js-verify/verify.mjs spec/vectors

Node 18 or later. CI runs it on every push (`.github/workflows/tests.yml`).

If you change the spec, change both implementations and the vectors in
the same pull request. If the two implementations disagree on a vector,
the spec is not precise enough: fix the text first.
