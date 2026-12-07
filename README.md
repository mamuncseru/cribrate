# warrant

**Track what has been checked, by what, and by whom.**

Machines now write proofs, code and analyses faster than any person can
read them. The scarce resource in research is no longer producing results;
it is a qualified person's attention. `warrant` is a method and a small
command-line tool for spending that attention where nothing else can
replace it, and for keeping an honest record of the rest.

It does three things:

1. **Splits every claim into obligations**: the separate questions that
   must be answered before the claim can be trusted (does the conclusion
   follow, does the formal statement say what the prose says, did the code
   produce the numbers, was the rule fixed before the result was seen).
2. **Assigns each obligation to the cheapest checker that can be trusted
   with it.** A proof assistant checks derivations. Tests and re-runs check
   execution. An independent reviewer, human or model, hunts for errors. A
   named person checks meaning and takes responsibility.
3. **Computes the assurance level from the record.** Nobody types
   "verified". A person's sign-off is bound to a digest of what they looked
   at, so it expires when the material changes.

## What it looks like

```console
$ warrant queue --hours 2
For you (only a person can do these):
   1.    5 min  odd-sum / assumptions  [open, high]
   2.   15 min  odd-sum / derivation  [open, high]  -> warrant/sheets/odd-sum-derivation.md
   3.   10 min  prime-count / scope  [open, medium]
   4.   15 min  prime-count / fidelity  [open, medium]  -> warrant/sheets/prime-count-fidelity.md

  listed 45 min; whole backlog 45 min (0.8 h) in 4 items

$ warrant sign prime-count fidelity --minutes 12
recorded: Ada Lovelace pass prime-count / fidelity (3f1c0a9e2b7d)

$ warrant check
FAIL prime-count: level 2 (cross-examined), policy requires 3 for public claims
```

## Assurance levels

| Level | Name | Meaning |
|---:|---|---|
| 0 | asserted | Something a machine should have established is missing, or a check failed |
| 1 | machine-supported | Every machine obligation has recorded evidence |
| 2 | cross-examined | And an independent reviewer has attacked it, with no finding left open |
| 3 | attested | And a named person has signed every obligation that needs a person |
| 4 | independently attested | And at least one of those people is not the author |

## Start

```console
pip install -e .            # Python 3.10+, depends only on PyYAML
cd your-project
warrant init
warrant new main-theorem --kind theorem-formal --title "The main theorem"
```

Edit the claim file, attach the sheets a person will work through, then use
`warrant queue`, `warrant sample`, `warrant sign`, `warrant status`,
`warrant report` and `warrant check` (for CI). A runnable example is in
[examples/demo](examples/demo).

## Read next

- [The method](docs/method.md): the principles, where they come from, and
  what the tool cannot guarantee.
- [Protocols](docs/protocols.md): how to do each kind of check in the least
  time, with templates.
- [Adopting it](docs/adopting.md): putting an existing project under
  `warrant` in an afternoon, and keeping several projects in one weekly
  session.

## Status

Version 0.1. The file formats may change before 1.0.

## License

MIT.
