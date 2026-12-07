"""Exact binomial bounds.  Standard library only."""

from __future__ import annotations

from math import comb


def lower_bound(k: int, n: int, confidence: float = 0.95) -> float:
    """One-sided Clopper-Pearson lower bound on a proportion after k
    successes in n trials: the smallest p not rejected at the given level."""
    if not 0 <= k <= n or n == 0:
        raise ValueError("need 0 <= k <= n, n > 0")
    if k == 0:
        return 0.0
    alpha = 1 - confidence

    def tail(p):                       # P(X >= k | p)
        return sum(comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k, n + 1))

    lo, hi = 0.0, 1.0
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if tail(mid) < alpha else (lo, mid)
    return lo
