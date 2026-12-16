"""make_human.py - build the BLIND human-labelling sheet results/human.csv.

Usage: python -m uv run make_human.py [--version A]

Joins results/<V>.csv with runs/log-<V>.jsonl on (text, noise, level), samples
10 completed loops with random.seed(1) - at least 5 from the harsh conditions
(word 0.2, word 0.4, char 0.4) - shuffles them, and writes ONLY
id, original, final, human_kept (empty). No noise, level, score or verdict is
written or printed. To join the labels back later, match (original, final)
against runs/log-<V>.jsonl.
"""
import argparse
import csv
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HARSH = {("word", 0.2), ("word", 0.4), ("char", 0.4)}
N_TOTAL, N_HARSH = 10, 5


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--version", default="A")
    v = p.parse_args().version
    sys.stdout.reconfigure(encoding="utf-8")

    logs = {}
    with open(ROOT / "runs" / f"log-{v}.jsonl", encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            logs[(r["text"], r["noise"], float(r["level"]))] = r
    with open(ROOT / "results" / f"{v}.csv", encoding="utf-8", newline="") as f:
        keys = [(r["text"], r["noise"], float(r["level"])) for r in csv.DictReader(f)]
    rows = [logs[k] for k in keys if k in logs]

    random.seed(1)
    harsh = [r for r in rows if (r["noise"], float(r["level"])) in HARSH]
    mild = [r for r in rows if (r["noise"], float(r["level"])) not in HARSH]
    n_harsh = min(N_HARSH, len(harsh))
    picked = random.sample(harsh, n_harsh) + random.sample(mild, N_TOTAL - n_harsh)
    random.shuffle(picked)  # order must not reveal the condition

    out = ROOT / "results" / "human.csv"
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, quoting=csv.QUOTE_ALL)
        w.writerow(["id", "original", "final", "human_kept"])
        for i, r in enumerate(picked, 1):
            w.writerow([f"row_{i:02d}", r["original"], r["final"], ""])

    for i, r in enumerate(picked, 1):
        print(f"\n{'=' * 100}\nrow_{i:02d}\nORIGINAL: {r['original']}\n\nFINAL:    {r['final']}")
    print(f"\n{'=' * 100}\nwrote {out.relative_to(ROOT)} ({len(picked)} rows, human_kept empty)")


if __name__ == "__main__":
    main()
