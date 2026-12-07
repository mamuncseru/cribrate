# Demo

Two toy claims, to try every command. The reviewer entries in the claim
files are illustrative.

```console
cd examples/demo
warrant status
warrant queue
warrant sample odd-sum derivation -n 3 --always 6
warrant sign prime-count fidelity --minutes 12
warrant check
```

Nothing here is signed, so `warrant check` fails on the one public claim
until you sign its two human obligations.
