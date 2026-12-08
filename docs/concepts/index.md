# Needs and kinds

A claim is believed for separable reasons, and they differ in who can
establish them. cribrate calls them the claim's **needs**. The kind of a
claim fixes which needs it has; the type of a check fixes which needs it
can establish. Both are fixed in the code, so a claim file cannot say that
a check covers more than it does.

## What each kind of claim needs

| Kind | Needs | Typical claim |
|---|---|---|
| `theorem-formal` | derivation, statement, assumptions | a theorem proved in Lean |
| `theorem-prose` | derivation | a lemma proved on paper |
| `empirical` | execution, protocol, analysis | an experiment with a pre-registered decision rule |
| `computational` | execution, fidelity | a number computed by code |
| `literature` | sources | "X et al. showed Y" |

A need can be **skipped** with `waive: {need: reason}`. The reason is
printed on the brief, under *What nothing established*.

## Which check establishes which need

| Need | Question | Checks that can establish it |
|---|---|---|
| derivation | Does the conclusion follow? | [`lean`](../guides/lean.md) (proof kernel), [`reading`](../guides/reading.md) |
| statement | Does the formal statement say what the paper says? | [`reading`](../guides/reading.md) only |
| assumptions | Can the hypotheses hold together? | [`lean`](../guides/lean.md) with a witness |
| execution | Did this code produce these numbers? | [`command`](../guides/command.md), [`rerun`](../guides/rerun.md), [`values`](../guides/values.md) |
| fidelity | Does the code compute what the text describes? | [`differential`](../guides/differential.md), [`reading`](../guides/reading.md) |
| protocol | Was the rule fixed before the result? | [`git-order`](../guides/git-order.md) |
| analysis | Does the verdict follow from the data? | [`rule`](../guides/rule.md), [`reading`](../guides/reading.md) |
| sources | Do the cited works exist and say that? | [`citation`](../guides/citation.md), [`quote`](../guides/quote.md), [`reading`](../guides/reading.md) |

```mermaid
flowchart LR
    subgraph kinds [Kinds of claim]
        TF[theorem-formal]
        TP[theorem-prose]
        EM[empirical]
        CO[computational]
        LI[literature]
    end
    subgraph needs [Needs]
        der[derivation]
        sta[statement]
        ass[assumptions]
        exe[execution]
        fid[fidelity]
        pro[protocol]
        ana[analysis]
        sou[sources]
    end
    TF --> der & sta & ass
    TP --> der
    EM --> exe & pro & ana
    CO --> exe & fid
    LI --> sou
    der -.-> lean & reading
    sta -.-> reading
    ass -.-> lean
    exe -.-> command & rerun & values
    fid -.-> differential & reading
    pro -.-> gitorder[git-order]
    ana -.-> rule & reading
    sou -.-> citation & quote & reading
```

!!! you "You decide"

    The **statement** need of a formal theorem has exactly one check type
    that can meet it: a person reading the statement and its definitions.
    A kernel checks the statement it was given. Whether that is the
    statement of your paper is not something any machine here decides.

## The evidence classes

Every met need says **how** it was met, in one of these words, on the
status screen, the brief and the report:

| How | From |
|---|---|
| proof kernel | `lean` |
| executed | `command` |
| re-executed | `rerun` |
| recomputed | `values`, `rule` |
| independent recomputation | `differential` |
| version history | `git-order` |
| registry lookup | `citation` |
| text match | `quote` |
| read by a person | `reading` |

They are not ranked against each other and never added up:
[Why there is no score](no-score.md).

## Where to go next

- [Models prepare, tools decide](models-prepare.md): who does what.
- [Checks that check themselves](self-checking.md): why a passing check
  is not enough.
- [Guides](../guides/index.md): one page per check type.
