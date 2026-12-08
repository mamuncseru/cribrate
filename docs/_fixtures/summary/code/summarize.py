"""Write the means the report quotes, so each number in it has one source.

Full precision: the report rounds, the summary does not.  The sizes are
written too, because the report names them."""
import csv
import json
from pathlib import Path
from statistics import mean

with open("runs/instances.csv", encoding="utf-8", newline="") as f:
    rows = list(csv.DictReader(f))
summary = []
for m in sorted({int(r["m"]) for r in rows}):
    group = [r for r in rows if int(r["m"]) == m]
    summary.append({
        "m": m,
        "instances": len(group),
        "dqi_mean": mean(float(r["dqi"]) for r in group),
        "attack_mean": mean(float(r["attack"]) for r in group),
    })
out = Path("results/summary.json")
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
