# /// script
# requires-python = ">=3.10"
# dependencies = ["matplotlib"]
# ///
"""confusion.py - compare automatic judges with blind human labels (L09 Step 10B).

Usage: python -m uv run confusion.py [--version A]
In: results/human.csv, runs/log-<V>.jsonl, results/<V>.csv -> Out: results/confusion.md, .png
Positive = meaning kept (human_kept == "yes").
"""
import argparse
import csv
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parent
COS_T, LEV_T = 0.85, 0.75


def load(version: str) -> list[dict]:
    """Join human labels to the loop log (by original+final) and the results CSV."""
    with open(ROOT / "runs" / f"log-{version}.jsonl", encoding="utf-8") as f:
        log = {(r["original"].strip(), r["final"].strip()): r for r in map(json.loads, f)}
    with open(ROOT / "results" / f"{version}.csv", encoding="utf-8", newline="") as f:
        res = {(r["text"], r["noise"], float(r["level"])): r for r in csv.DictReader(f)}
    rows = []
    with open(ROOT / "results" / "human.csv", encoding="utf-8-sig", newline="") as f:
        for h in csv.DictReader(f):
            L = log[(h["original"].strip(), h["final"].strip())]
            c = res[(L["text"], L["noise"], float(L["level"]))]
            rows.append({"id": h["id"], "cond": f"{L['noise']} {L['level']}",
                         "human": h["human_kept"].strip().lower() == "yes",
                         "judge": bool(L["judge"].get("meaning_preserved")),
                         "score": L["judge"].get("score"),
                         "lev": float(c["levenshtein_sim"]),
                         "cos": float(c["cosine_sim"]) if c["cosine_sim"] else None})
    return rows


def confusion(rows: list[dict], pred) -> dict:
    m = {"TP": 0, "FP": 0, "FN": 0, "TN": 0}
    for r in rows:
        m[("T" if pred(r) == r["human"] else "F") + ("P" if pred(r) else "N")] += 1
    tp = m["TP"]
    m["acc"] = (tp + m["TN"]) / len(rows) if rows else 0.0
    m["prec"] = tp / (tp + m["FP"]) if tp + m["FP"] else 0.0
    m["rec"] = tp / (tp + m["FN"]) if tp + m["FN"] else 0.0
    return m


def write_md(rows, judge, base, base_name, path: Path) -> None:
    def ids(pred, want_p, want_h):
        return ", ".join(r["id"] for r in rows if pred(r) == want_p and r["human"] == want_h) or "-"

    lev = lambda r: r["lev"] >= LEV_T  # noqa: E731
    lines = [
        "# Step 10 — Judges vs. blind human labels (Version A)", "",
        f"{len(rows)} blind-labelled loops; **Positive = meaning kept** (`human_kept = yes`).", "",
        "> `cosine_sim` is null for every loop: Windows Application Control (WDAC) blocks the "
        "native DLLs of torch / sklearn / model2vec_rs, so no local embedding model can load. "
        f"The automated similarity baseline is therefore **`levenshtein_sim >= {LEV_T}`** "
        f"instead of `cosine_sim >= {COS_T}`.", "",
        "| Classifier | TP | FP | FN | TN | Accuracy | Precision | Recall |",
        "|---|---|---|---|---|---|---|---|"]
    for name, m in (("Judge agent (`meaning_preserved`)", judge), (base_name, base)):
        lines.append(f"| {name} | {m['TP']} | {m['FP']} | {m['FN']} | {m['TN']} | "
                     f"{m['acc']:.0%} | {m['prec']:.0%} | {m['rec']:.0%} |")
    lines += ["", "## Per-row detail", "",
              "| id | condition | human | judge | score | levenshtein_sim | lev ≥ 0.75 |",
              "|---|---|---|---|---|---|---|"]
    yn = {True: "yes", False: "no"}
    lines += [f"| {r['id']} | {r['cond']} | {yn[r['human']]} | {yn[r['judge']]} | {r['score']} | "
              f"{r['lev']:.4f} | {yn[lev(r)]} |" for r in rows]
    better = "The LLM judge" if judge["acc"] > base["acc"] else "The similarity baseline"
    edge = [r["id"] for r in rows if r["lev"] == LEV_T]
    lines += ["", "## Which judge agrees more with the humans?", "",
              f"**{better}**: {judge['acc']:.0%} accuracy for the judge agent vs "
              f"{base['acc']:.0%} for {base_name}. The judge has no false negatives "
              f"(recall {judge['rec']:.0%}); the string baseline misses kept meaning "
              f"(FN: {ids(lev, False, True)}) and passes broken text (FP: {ids(lev, True, False)})."
              + (f" Note: {', '.join(edge)} sits exactly at {LEV_T:.4f}, so `>=` counts it as kept; "
                 f"with a strict `>` the baseline would reach "
                 f"{confusion(rows, lambda r: r['lev'] > LEV_T)['acc']:.0%}." if edge else ""),
              "", "## Error analysis", "",
              f"**Judge false positive — {ids(lambda r: r['judge'], True, False)}.** The final text "
              "turned *Dr. Talia Brenner* into *Dr. Talai Bagnioner*, *Dr. Marcus Ellery* into "
              "*Dr. Markus Elro* and *Harwick* into *Arwick*. The judge itself set `names_ok: false` "
              "and gave score 2, yet still returned `meaning_preserved: true` — violating its own "
              "rubric line *\"one lost 'not' or changed name breaks the meaning\"*. The human "
              "correctly said *no*: a report about the wrong researchers is not the same report.", "",
              "**Why string similarity fails.**", "",
              "- *Paraphrases (row_02, row_06):* the idiom-heavy therapy text comes back with "
              "different but equivalent wording (*on pins and needles* → *on edge*, *get things off "
              "my chest* → *open up*). Meaning is kept, but character edit distance is large, so "
              "`levenshtein_sim` ≈ 0.59 → false negatives. row_09 (0.62) fails the same way.",
              "- *Word noise (row_10):* the output keeps the original's skeleton (date, *120 adult "
              "volunteers*, *7 hours*, sentence order) while inserting *banana a sandwich "
              "umbrella* and *did not penguin find*. Most characters still line up, so "
              f"`levenshtein_sim` = {next(r['lev'] for r in rows if r['id'] == 'row_10'):.2f} "
              "clears the threshold → false positive. row_05 (garbled names, 0.81) slips "
              "through for the same reason.",
              "- Character overlap measures *surface form*, not *meaning*: a semantic rubric "
              "(names, numbers, negations, invention) is what separates these cases.", ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def draw(mats: list[tuple[str, dict]], path: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(11, 5), dpi=160)
    for ax, (title, m) in zip(axes, mats):
        grid = [[m["TP"], m["FN"]], [m["FP"], m["TN"]]]  # rows = human, cols = predicted
        ax.imshow(grid, cmap="Blues", vmin=0, vmax=sum(map(sum, grid)))
        names = [["TP", "FN"], ["FP", "TN"]]
        for i, j in ((0, 0), (0, 1), (1, 0), (1, 1)):
            ax.text(j, i, f"{names[i][j]}\n{grid[i][j]}", ha="center", va="center", fontsize=16,
                    fontweight="bold", color="white" if grid[i][j] >= 4 else "#1b2a41")
        ax.set_xticks([0, 1], ["Pred: kept", "Pred: broken"])
        ax.set_yticks([0, 1], ["Human: kept", "Human: broken"])
        ax.set_title(title, fontsize=13, fontweight="bold")
        ax.set_xlabel(f"acc {m['acc']:.0%}   ·   prec {m['prec']:.0%}   ·   rec {m['rec']:.0%}",
                      fontsize=11)
    fig.suptitle("Confusion vs. blind human labels (n=10, Positive = meaning kept)\n"
                 "cosine_sim N/A (WDAC blocked) → Levenshtein baseline", fontsize=12)
    fig.tight_layout()
    fig.savefig(path)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--version", default="A")
    v = p.parse_args().version
    sys.stdout.reconfigure(encoding="utf-8")
    rows = load(v)
    judge = confusion(rows, lambda r: r["judge"])
    if all(r["cos"] is not None for r in rows):
        base_name, base = f"`cosine_sim >= {COS_T}`", confusion(rows, lambda r: r["cos"] >= COS_T)
    else:
        base_name, base = f"`levenshtein_sim >= {LEV_T}`", confusion(rows, lambda r: r["lev"] >= LEV_T)
    write_md(rows, judge, base, base_name, ROOT / "results" / "confusion.md")
    draw([("Judge Agent", judge), (base_name.strip("`").replace("levenshtein_sim", "Levenshtein"),
                                   base)], ROOT / "results" / "confusion.png")
    print("wrote results/confusion.md and results/confusion.png")


if __name__ == "__main__":
    main()
