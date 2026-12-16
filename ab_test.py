"""ab_test.py - paired permutation A/B test of translator prompt versions (L09 Step 11).

Usage: python -m uv run ab_test.py [--a A] [--b B] [--n 10000]
Pairs results/<A>.csv and results/<B>.csv by (text, noise, level) and tests
H0: version B is not better than version A, with a one-sided paired sign-flip
permutation test: p = count(perm_mean_diff >= observed_mean_diff) / n.
Writes results/ab.md.
"""
import argparse
import csv
import random
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
METRICS = [("judge_score", "judge_score (1-5)"),
           ("levenshtein_sim", "levenshtein_sim"),
           ("cosine_sim", "cosine_sim")]
ALPHA = 0.05


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def load(version: str) -> dict:
    with open(ROOT / "results" / f"{version}.csv", encoding="utf-8", newline="") as f:
        return {(r["text"], r["noise"], float(r["level"])): r for r in csv.DictReader(f)}


def permutation_test(diffs: list[float], n_perm: int, seed: int = 0) -> float:
    """One-sided p-value for mean(diffs) > 0 under random sign flips."""
    random.seed(seed)
    observed = sum(diffs) / len(diffs)
    hits = 0
    for _ in range(n_perm):
        perm = sum(d if random.random() < 0.5 else -d for d in diffs) / len(diffs)
        if perm >= observed - 1e-12:  # tolerance for float round-off
            hits += 1
    return hits / n_perm


def analyse(pairs, metric: str, n_perm: int):
    vals = [(num(a[metric]), num(b[metric])) for a, b in pairs]
    vals = [(x, y) for x, y in vals if x is not None and y is not None]
    if not vals:
        return None
    diffs = [y - x for x, y in vals]
    md = statistics.fmean(diffs)
    sd = statistics.stdev(diffs) if len(diffs) > 1 else 0.0
    return {"n": len(vals), "mean_a": statistics.fmean(x for x, _ in vals),
            "mean_b": statistics.fmean(y for _, y in vals), "diff": md,
            "p": permutation_test(diffs, n_perm), "d": md / sd if sd else None}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--a", default="A")
    p.add_argument("--b", default="B")
    p.add_argument("--n", type=int, default=10_000)
    args = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    A, B = load(args.a), load(args.b)
    keys = sorted(set(A) & set(B))
    grid = [(t.stem, n, l) for t in sorted((ROOT / "texts").glob("t*.txt"))
            for n, l in (("none", 0.0), ("char", 0.2), ("char", 0.4), ("word", 0.2), ("word", 0.4))]
    only = [k for k in grid if k not in keys]
    pairs = [(A[k], B[k]) for k in keys]

    lines = [f"# Step 11 — Paired permutation A/B test: Version {args.b} vs Version {args.a}", "",
             f"**H0:** version {args.b} is not better than version {args.a} "
             f"(H1: mean paired difference {args.b} − {args.a} > 0).", "",
             f"- Matched pairs (same text, noise, level; completed in both runs): **{len(keys)}** "
             f"of {len(grid)} grid cells",
             f"- Unmatched cells (loop refused/failed in A, B or both): "
             f"{', '.join(f'{t} {n} {l}' for t, n, l in only) or 'none'}",
             f"- Test: one-sided paired sign-flip permutation, {args.n:,} permutations, "
             f"`random.seed(0)`; p = #(perm mean diff ≥ observed) / {args.n:,}",
             "- Effect size = mean diff / sample SD of paired differences", "",
             f"| Metric | n | Mean {args.a} | Mean {args.b} | Mean diff ({args.b}−{args.a}) "
             "| One-sided p | Effect size |",
             "|---|---|---|---|---|---|---|"]
    results = {}
    for key, label in METRICS:
        r = analyse(pairs, key, args.n)
        results[key] = r
        if r is None:
            lines.append(f"| {label} | – | – | – | – | – | N/A (WDAC blocked) |")
            continue
        d = "–" if r["d"] is None else f"{r['d']:+.3f}"
        lines.append(f"| {label} | {r['n']} | {r['mean_a']:.4f} | {r['mean_b']:.4f} | "
                     f"{r['diff']:+.4f} | {r['p']:.4f} | {d} |")
    if results["cosine_sim"] is None:
        lines += ["", "> cosine_sim: N/A (WDAC blocked) — Windows Application Control blocks "
                      "the torch / sklearn / model2vec_rs DLLs, so no embedding model can load."]

    js, lv = results["judge_score"], results["levenshtein_sim"]
    if js["p"] < ALPHA and lv["p"] < ALPHA:
        concl = (f"With p = {js['p']:.4f} for judge_score and p = {lv['p']:.4f} for "
                 f"levenshtein_sim (both < {ALPHA}), we reject H0: version {args.b} shows a "
                 f"statistically significant improvement over version {args.a}.")
    elif lv["p"] < ALPHA or js["p"] < ALPHA:
        win, lose = (lv, js) if lv["p"] < ALPHA else (js, lv)
        wn, ln = ("levenshtein_sim", "judge_score") if win is lv else ("judge_score", "levenshtein_sim")
        concl = (f"Version {args.b} significantly improves {wn} (p = {win['p']:.4f}) but not "
                 f"{ln} (p = {lose['p']:.4f}), so for {ln} we fail to reject H0: no statistically "
                 f"significant improvement in "
                 f"{'judged meaning preservation' if ln == 'judge_score' else 'string similarity'}"
                 f" was proven on these {len(keys)} pairs.")
    else:
        concl = (f"With p = {js['p']:.4f} for judge_score and p = {lv['p']:.4f} for "
                 f"levenshtein_sim (both ≥ {ALPHA}), we fail to reject H0: no statistically "
                 f"significant improvement of version {args.b} over version {args.a} was proven "
                 f"on these {len(keys)} pairs.")
    lines += ["", "## Conclusion", "", concl, ""]
    out = ROOT / "results" / "ab.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
