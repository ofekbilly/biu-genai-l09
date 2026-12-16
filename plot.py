# /// script
# requires-python = ">=3.10"
# dependencies = ["matplotlib"]
# ///
"""plot.py - noise-sensitivity plot for one prompt version.

Usage: python -m uv run plot.py --version A   -> results/noise-A.png
Reads results/<V>.csv; the `none 0.0` rows are the 0% baseline of both panels.
"""
import argparse
import csv
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parent
LEVELS = [0.0, 0.2, 0.4]
SERIES = [("levenshtein_sim", "Levenshtein similarity", "#2a6fdb", "o"),
          ("judge_norm", "Judge score / 5", "#d9541e", "s"),
          ("cosine_sim", "Cosine similarity", "#2e9e5b", "^")]


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def load_means(csv_path: Path) -> dict:
    """means[noise][metric][level] = (mean over texts, n texts) or None."""
    vals = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    with open(csv_path, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            level = float(row["level"])
            judge = num(row["judge_score"])
            point = {"levenshtein_sim": num(row["levenshtein_sim"]),
                     "judge_norm": None if judge is None else judge / 5,
                     "cosine_sim": num(row["cosine_sim"])}
            panels = ["char", "word"] if row["noise"] == "none" else [row["noise"]]
            for panel in panels:
                for metric, v in point.items():
                    if v is not None:
                        vals[panel][metric][level].append(v)
    return {p: {m: {l: ((sum(x) / len(x), len(x)) if x else None) for l, x in lv.items()}
                for m, lv in mv.items()} for p, mv in vals.items()}


def plot(version: str) -> Path:
    means = load_means(ROOT / "results" / f"{version}.csv")
    has_cos = any(means.get(p, {}).get("cosine_sim") for p in ("char", "word"))
    fig, axes = plt.subplots(1, 2, figsize=(12, 5.2), sharey=True, dpi=160)
    for ax, (panel, title) in zip(axes, [("char", "Char Noise"), ("word", "Word Noise")]):
        for metric, label, color, marker in SERIES:
            series = means.get(panel, {}).get(metric, {})
            pts = [(l, series.get(l)) for l in LEVELS if series.get(l) is not None]
            if not pts:
                continue
            xs = [x for x, _ in pts]
            ys = [mn for _, (mn, _) in pts]
            ax.plot(xs, ys, marker=marker, color=color, lw=2.2, ms=7, label=label)
            dy = -15 if metric == "judge_norm" else 9  # keep labels apart
            for x, (y, n) in pts:
                tag = f"{y:.2f}" + (f" (n={n})" if n < 4 else "")
                ax.annotate(tag, (x, y), textcoords="offset points",
                            xytext=(0, dy), ha="center", fontsize=8, color=color)
        if not has_cos:
            ax.plot([], [], " ", label="cosine_sim: N/A (WDAC blocked)")
        ax.set_title(title, fontsize=13, fontweight="bold")
        ax.set_xticks(LEVELS, [f"{int(l * 100)}%" for l in LEVELS])
        ax.set_xlim(-0.03, 0.43)
        ax.set_ylim(0.0, 1.05)
        ax.set_xlabel("Noise level (fraction of characters / words corrupted)")
        ax.grid(True, alpha=0.35, ls="--")
        ax.legend(loc="lower left", fontsize=9, framealpha=0.9)
    axes[0].set_ylabel("Normalized score (0 = worst, 1 = best)")
    sub = "mean over texts t1-t4 (n<4 where a loop was refused by the API), seed 42;\n EN→FR→HE→EN with blind Haiku hops, Sonnet judge"
    if not has_cos:
        sub += "; cosine_sim N/A (WDAC blocked)"
    fig.suptitle(f"Translation-loop sensitivity to input noise — Version {version}\n{sub}",
                 fontsize=12)
    fig.tight_layout()
    out = ROOT / "results" / f"noise-{version}.png"
    fig.savefig(out)
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--version", default="A")
    print(f"saved {plot(p.parse_args().version).relative_to(ROOT)}")


if __name__ == "__main__":
    main()
