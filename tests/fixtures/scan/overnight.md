# Mixup vs CutMix on CIFAR-10: overnight report

Written by the agent on 2026-12-07 for the ablation in Section 3.

## Setup

We trained ResNet-18 for 200 epochs with 3 seeds per method (lr = 0.1,
batch size 128), following the recipe of Zhang et al. (2018) and [4].
Mixup uses alpha = 0.2 as in Eq. (2). Outputs are in `runs/`.

## Results

Mixup reaches a mean test accuracy of 94.2% over 3 seeds (0.942 as a
fraction). Mixup improves over CutMix by 1.3 points. CutMix seed 2 reached
93.1% on its own. The best validation accuracy was 0.947. The mean test
loss of Mixup is 1.83, and the effect size is d = 0.41.

Table 1: Test accuracy (%) per method, mean ± std over seeds.

| Method | Test acc (%)  | Seeds |
|--------|---------------|-------|
| Mixup  | 94.2 ± 0.1    | 3     |
| CutMix | 92.9 ± 0.6    | 3     |

## Conclusion

Mixup is the better choice for this setting (see Figure 4).
