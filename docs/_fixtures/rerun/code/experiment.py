"""A seeded toy experiment: estimate pi by Monte Carlo for three sample sizes."""
import csv
import random
from pathlib import Path

out = Path("data/results.csv")
out.parent.mkdir(parents=True, exist_ok=True)
rng = random.Random(2026)
with out.open("w", encoding="utf-8", newline="") as f:
    w = csv.writer(f, lineterminator="\n")
    w.writerow(["samples", "estimate"])
    for n in (1000, 10000, 100000):
        hits = sum(rng.random() ** 2 + rng.random() ** 2 < 1 for _ in range(n))
        w.writerow([n, f"{4 * hits / n:.4f}"])
