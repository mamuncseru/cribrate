"""Stands in for the experiment named in the registration."""
print("m,baseline,attack")
for m in (20, 40, 60, 80, 100):
    print(f"{m},{0.5 + m / 400:.2f},{0.55 + m / 1000:.2f}")
