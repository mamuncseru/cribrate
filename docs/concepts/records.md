# Records and signatures

Everything cribrate remembers is a **record**: one immutable JSON file per
result, answer, signature or audit, under `cribrate/records/`, named by the
SHA-256 of its own content. Commit them with the project.

```text
cribrate/records/<claim>/<id[:2]>/<id>.json
```

## Four consequences

1. **Nothing is edited.** A changed answer is a new record that names the
   old one in `supersedes`. Taking an answer back is `answer CLAIM#N
   unsure`; withdrawing a signature is `sign CLAIM --retract`.
2. **State is computed, not stored.** Where a claim stands is a function
   of the claim file, the files it names and the set of records. A record
   about content that is no longer there is ignored, and counts again if
   the content comes back.
3. **Merging is set union.** Two people adding records on two branches
   never touch the same file.
4. **Tampering shows.** A file whose content does not hash to its name
   counts for nothing; a signature lists the records it covers, so
   removing one is visible.

## Names and keys

Without a `cribrate/signers` file, names are typed and labelled
**unsigned name** wherever they appear: enough for one person keeping a
record, nothing to anyone else. With one, an answer or signature counts
only if a listed SSH key signed it:

```console
$ cribrate identity --name "Ada Lovelace" --key ~/.ssh/id_ed25519
$ cribrate identity --enroll      # adds your public key to cribrate/signers
```

Have the change to `cribrate/signers` reviewed like any other commit.

## How a reader checks

```console
$ cribrate verify                       # runs nothing
$ cribrate verify --signers my-keys     # trust your own key list
```

This is `verify` on the demo after `cribrate run`, before anyone answered:

```console
--8<-- "_transcripts/demo-verify.txt"
```

!!! limit "Limit"

    `verify` checks digests and signatures. A PASS means a recorded result
    exists for exactly these files, not that you watched it pass; to see
    that, run `cribrate run --force`, in a container if you do not trust
    the repository. A signature shows who signed, not how carefully. The
    full threat model is in the reference: [Records, names and
    signatures](../records.md#what-is-and-is-not-protected).
