"""The three estimates the method uses.  Exact, standard library only."""

from __future__ import annotations

from math import comb


def defect_bound(sampled: int, total: int, confidence: float = 0.95) -> int:
    """A person checked ``sampled`` items drawn at random from ``total`` and
    found nothing wrong.  Returns the largest number of defective items in
    the whole set that this outcome does not rule out at the given
    confidence (exact, hypergeometric)."""
    if not 0 < sampled <= total:
        raise ValueError("need 0 < sampled <= total")
    alpha = 1 - confidence
    denom = comb(total, sampled)
    d = 0
    while d + 1 <= total - sampled and comb(total - d - 1, sampled) / denom >= alpha:
        d += 1
    return d


def sample_size(total: int, tolerate: int, confidence: float = 0.95) -> int:
    """Smallest clean random sample that rules out more than ``tolerate``
    defective items among ``total``."""
    for n in range(1, total + 1):
        if defect_bound(n, total, confidence) <= tolerate:
            return n
    return total


def two_reviewers(n1: int, n2: int, both: int) -> dict:
    """Two reviewers worked independently and found n1 and n2 errors, of
    which ``both`` were found by each.  Chapman's form of the
    Lincoln-Petersen capture-recapture estimate of the total."""
    if both > min(n1, n2) or min(n1, n2, both) < 0:
        raise ValueError("need 0 <= both <= min(n1, n2)")
    found = n1 + n2 - both
    total = (n1 + 1) * (n2 + 1) / (both + 1) - 1
    return dict(found=found, estimated_total=total, estimated_remaining=max(0.0, total - found))


def seeded(planted: int, caught: int, real_found: int) -> dict:
    """Known errors were planted before a review; the reviewer caught
    ``caught`` of them and reported ``real_found`` real ones.  The catch
    rate calibrates the reviewer (error seeding, Mills 1972)."""
    if not 0 <= caught <= planted or planted == 0 or real_found < 0:
        raise ValueError("need 0 <= caught <= planted, planted > 0")
    rate = caught / planted
    if rate == 0:
        return dict(detection_rate=0.0, estimated_total=None, estimated_remaining=None)
    total = real_found / rate
    return dict(detection_rate=rate, estimated_total=total, estimated_remaining=total - real_found)
