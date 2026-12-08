# rule

A pre-registered decision rule, executed on the data: the verdict the text
reports is the verdict the rule gives.

| Establishes | Evidence | Tests itself by |
|---|---|---|
| analysis | recomputed | rescaling each data column; a verdict that never moves is vacuous |

## When to use it

When a result is a verdict (KILL / SURVIVES, better / worse, replicated /
not) decided by a rule written down before the data existed. Pair it with
[`git-order`](git-order.md) to show the rule came first.

## Minimal YAML

From [`docs/_fixtures/rule`](https://github.com/mamuncseru/cribrate/tree/main/docs/_fixtures/rule):

```yaml title="cribrate/claims/survives-attack.yml"
--8<-- "_fixtures/rule/cribrate/claims/survives-attack.yml"
```

```text title="data/attack.csv"
--8<-- "_fixtures/rule/data/attack.csv"
```

| Option | Meaning |
|---|---|
| `data` | `{name: file}`; CSV loads as a list of rows (dicts, numbers parsed), JSON as itself |
| `rules` | `[{name, when}]`; the first rule whose expression is true is the verdict |
| `otherwise` | the verdict when no rule fires (default `SURVIVES`) |
| `claimed` | the verdict the text reports |

Expressions are Python over the named data with `any all sum min max len
abs sorted round mean stdev sqrt log float int range zip enumerate set`
and comprehensions. No attribute access, no other names: a claim file
cannot run arbitrary code through a rule.

## Real output

```console
--8<-- "_transcripts/rule-run.txt"
```

## How it fails

At m = 100 the attack now reaches 0.76 against the baseline's 0.75:

```console
--8<-- "_transcripts/rule-fail.txt"
```

## How it tests itself

Each numeric column is multiplied in turn by 0, 0.5, 2, 10 and −1, and the
rule re-run. If no rescaling of any column changes the verdict, the rule as
coded cannot tell outcomes apart on this data. Here the rule was replaced
by one that looks only at the number of rows:

```console
--8<-- "_transcripts/rule-vacuous.txt"
```

## What you will be asked

Nothing, from the check itself. But two things stay with a person, and the
brief says so:

!!! you "You decide"

    Whether the rule's code is a faithful reading of the registered prose
    (add a [`reading`](reading.md) with `establishes: analysis` if that
    needs a second pair of eyes), and whether the data file holds the runs
    the registration named.

!!! limit "Limit"

    Which runs entered the data file is not checked here. A rule that was
    tuned after pilot runs passes the same way; only the registration's
    commit order ([`git-order`](git-order.md)) and its external timestamp
    speak to that.
