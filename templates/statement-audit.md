# Statement audit: <theorem name>

Formal statement: `<file>:<line>`. Paper statement: <section, theorem number>.
Proof status: checked by <proof assistant, version>; axioms used: <list>.

You are checking that the formal statement says what the paper says. You
are not checking the proof.

## 1. Definitions the statement depends on

Standard-library definitions are not listed.

- [ ] 1. `<Name>` (`<file>:<line>`). Reads: <one plain sentence>.
      Question: <what would be different if this were defined wrongly?>
- [ ] 2. ...

## 2. Hypotheses

- [ ] (H1) `<formal>`: <plain reading>. Needed because: <reason>.
- [ ] The hypotheses can hold together. Witness: <a concrete object>.

## 3. Conclusion

- [ ] `<formal>` matches: "<the paper's sentence>".

## 4. What the theorem does not say

- <e.g. nothing about running time>
- <e.g. only for odd primes>
- [ ] I have added anything missing from this list.

## 5. Worked example (by hand)

<Small concrete instance, with the expected intermediate values. The values
were checked against code: `<script>`.>

- [ ] Done by hand, values agree.
