# Records, names and signatures

## Records

Everything cribrate remembers is a record: one immutable JSON file per
result, answer, signature or audit.

```
cribrate/records/<claim>/<id[:2]>/<id>.json      id = sha256 of the record without its signature
```

| Field | Meaning |
|---|---|
| `schema` | Format version (1). |
| `kind` | `result`, `answer`, `signature` or `audit`. |
| `claim` | The claim it belongs to. |
| `subject` | The digest of what it is about: for a result, the claim's kind and statement, the check as written and every file it depends on; for an answer, the question; for a signature or an audit, the whole claim as it stood. |
| `actor` | Who made it: the tool for a result, a person's name otherwise. |
| `at` | When. Shown to readers; never used to order records. |
| `supersedes` | Ids of the records this one replaces. |
| `body` | The content: status and summary, the answer and its reason, the list of records a signature covers. |
| `sig` | For a person's record, an SSH signature of everything above. |

Consequences of the format:

- **Nothing is edited.** A changed answer is a new record that names the
  old one in `supersedes`. `cribrate answer CLAIM#N unsure` takes an answer
  back; `cribrate sign CLAIM --retract` withdraws a signature.
- **State is computed.** Where a claim stands is a function of the claim
  file, the files it names and the set of records. A record whose subject
  is not the present content is ignored, and counts again if the content
  comes back.
- **Merging is set union.** Two people adding records on two branches
  never touch the same file. If they gave opposite answers to the same
  question the claim fails until someone records a new answer.
- **Tampering shows.** A file whose content does not hash to its name is
  reported and counts for nothing. A signature lists the ids of the results
  and answers that were on the brief; if one is removed the signature stops
  applying. Git history is the log of who added what and when.

Bulk detail (which files a result depended on, cached registry lookups) is
kept in `.cribrate/`, which is not committed.

## Names

Tell the tool who you are once per machine:

```console
cribrate identity --name "Ada Lovelace"
```

Without a signers file, answers and signatures carry that name as typed and
are labelled **unsigned name** wherever they are shown. This is enough for
one person keeping their own record. It shows nothing to anyone else.

## Signing keys

```console
cribrate identity --key ~/.ssh/id_ed25519     # an Ed25519 or RSA key
cribrate identity --enroll                    # add it to cribrate/signers
```

`cribrate/signers` lists one `name keytype key` per line. Once it exists,
an answer, signature or audit counts only if it carries a valid signature
by a listed key, and it is shown under the name the file gives that key,
whatever name was typed. Signatures use the SSH signature format with the
namespace `cribrate-record-v1`, so a signature made for a login, a commit
or anything else cannot be reused here. They are made and checked in Python
and do not depend on the installed OpenSSH; one made with
`ssh-keygen -Y sign -n cribrate-record-v1` verifies the same way.

## Reading someone else's record

```console
cribrate verify                      # nothing is executed
cribrate verify --signers my-keys    # trust your own list instead of the repository's
```

`verify` recomputes every digest from the files present, checks every
record against its name and every signature against the signer list, and
prints the fingerprints it relied on. The list inside a repository is
written by the repository's authors, so it is their statement of who they
are. Confirm the fingerprints with their owners by another channel, or
pass your own list.

`verify` does not run checks. A PASS means that a recorded result exists
for exactly the files in front of you, not that you saw it pass. To see
that, run the checks yourself (`cribrate run --force`), in a container if
you do not trust the repository: checks execute the project's code.

## What is and is not protected

With a signers file:

- Nobody can record an answer or a signature in an enrolled person's name
  without that person's key.
- A reader can check offline who signed which content.
- Removing or altering a record that a signature covers is detected.

Not protected by anything here:

- An assistant or other software on the signer's own machine using a key
  kept in a file, changing the content between reading and signing,
  changing what is displayed, or changing the tool. A key that needs a
  physical touch would prevent a signature without an act by its holder;
  such keys are not supported yet.
- A signature given by habit. A signature gives attribution and
  accountability. It does not prove attention.
- Anything at all when names are typed.
- One person enrolling under two names.
- Results. They are produced by whoever ran the tool and are not signed;
  a reader who doubts them reruns the checks.

## Not built yet

Changes to the signers file are ordinary commits, not signed records, and
keys carry no validity dates. Hardware-backed and agent-held keys cannot
sign. `run` has no `-j`. Re-running a repository you did not write is not
sandboxed.
