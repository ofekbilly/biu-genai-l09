"""run_loop.py - L09 orchestrator: noise -> FR -> HE -> EN -> judge, over a grid.

Usage: python -m uv run run_loop.py --version A   (or --version B)

Grid: texts/t*.txt x 5 noise conditions (seed 42). Every step is a fresh,
isolated `claude -p` process (see claude_cli.py). Outputs:
  runs/log-<V>.jsonl   one line per loop with every intermediate text + verdict
  results/<V>.csv      metrics, judge score, tokens, cost and time per loop
"""
import argparse
import csv
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import claude_cli
from judge_tools import metrics
from noise import char_noise, word_noise

ROOT = Path(__file__).resolve().parent
CONDITIONS = [("none", 0.0), ("char", 0.2), ("char", 0.4), ("word", 0.2), ("word", 0.4)]
SEED = 42
HOPS = [("french", "translator-fr"), ("hebrew", "translator-he"), ("final", "translator-en")]
CSV_COLS = ["text", "noise", "level", "cosine_sim", "levenshtein_sim", "judge_score",
            "meaning_preserved", "input_tokens", "output_tokens", "cost_usd", "seconds"]
JUDGE_MSG = """ORIGINAL_FILE content:
<<<
{original}
>>>

FINAL_FILE content:
<<<
{final}
>>>

judge_tools.py has already been run on ORIGINAL vs FINAL; its output is:
{metrics}

Do not run any command. Apply the rubric and reply with the JSON object only."""


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8").strip()


def apply_noise(text: str, kind: str, level: float) -> str:
    if kind == "none":
        return text
    return (char_noise if kind == "char" else word_noise)(text, level, SEED)


def run_one(job: dict, prompts: dict) -> dict:
    """One full loop: noise, three blind translation hops, then the judge."""
    rec = {"id": job["id"], "text": job["text"], "noise": job["noise"],
           "level": job["level"], "original": job["original"]}
    rec["noisy"] = apply_noise(job["original"], job["noise"], job["level"])
    usage = {"input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0, "seconds": 0.0}

    def add(r: claude_cli.CallResult) -> None:
        for k in usage:
            usage[k] += getattr(r, k)

    current = rec["noisy"]
    for field, agent in HOPS:  # each hop sees ONLY the previous hop's output
        r = claude_cli.call(prompts[agent], current, model="haiku")
        add(r)
        current = rec[field] = r.text

    m = metrics(rec["original"], rec["final"])
    msg = JUDGE_MSG.format(original=rec["original"], final=rec["final"],
                           metrics=json.dumps(m))
    r = claude_cli.call(prompts["judge"], msg, model="sonnet")
    add(r)
    try:
        verdict = claude_cli.extract_json(r.text)
    except ValueError:
        verdict = {"score": None, "meaning_preserved": None, "reason": "unparseable",
                   "raw": r.text}
    rec["judge"] = verdict
    rec["metrics"] = m
    rec["usage"] = {k: round(v, 6) for k, v in usage.items()}
    return rec


def csv_row(rec: dict) -> dict:
    m, j, u = rec["metrics"], rec["judge"], rec["usage"]
    return {"text": rec["text"], "noise": rec["noise"], "level": rec["level"],
            "cosine_sim": "" if m["cosine_sim"] is None else m["cosine_sim"],
            "levenshtein_sim": m["levenshtein_sim"], "judge_score": j.get("score"),
            "meaning_preserved": j.get("meaning_preserved"),
            "input_tokens": u["input_tokens"], "output_tokens": u["output_tokens"],
            "cost_usd": round(u["cost_usd"], 6), "seconds": round(u["seconds"], 2)}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--version", required=True, help="prompt version folder, e.g. A or B")
    p.add_argument("--workers", type=int, default=4)
    a = p.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    vdir = ROOT / "versions" / a.version
    prompts = {name: read(vdir / f"{name}.md") for _, name in HOPS}
    prompts["judge"] = read(ROOT / "versions" / "judge.md")

    jobs = []
    for tf in sorted((ROOT / "texts").glob("t*.txt")):
        for kind, level in CONDITIONS:
            jobs.append({"id": f"{a.version}-{tf.stem}-{kind}-{level}", "text": tf.stem,
                         "noise": kind, "level": level, "original": read(tf)})

    (ROOT / "runs").mkdir(exist_ok=True)
    (ROOT / "results").mkdir(exist_ok=True)
    log_path = ROOT / "runs" / f"log-{a.version}.jsonl"
    csv_path = ROOT / "results" / f"{a.version}.csv"
    lock, done, results, failed = threading.Lock(), 0, [], []
    n = len(jobs)

    with open(log_path, "w", encoding="utf-8") as log, \
            ThreadPoolExecutor(max_workers=a.workers) as pool:
        futures = {pool.submit(run_one, j, prompts): j for j in jobs}
        for fut in as_completed(futures):
            job = futures[fut]
            with lock:
                done += 1
                try:
                    rec = fut.result()
                except Exception as e:  # keep the grid going; report at the end
                    failed.append(job["id"])
                    print(f"[{done:2d}/{n}] {job['id']:<22} FAILED: {e}", flush=True)
                    continue
                results.append(rec)
                log.write(json.dumps(rec, ensure_ascii=False) + "\n")
                log.flush()
                print(f"[{done:2d}/{n}] {rec['id']:<22} lev={rec['metrics']['levenshtein_sim']:.3f}"
                      f" judge={rec['judge'].get('score')} {rec['usage']['seconds']:.0f}s",
                      flush=True)

    order = {(t, k, l): i for i, (t, (k, l)) in enumerate(
        (j["text"], (j["noise"], j["level"])) for j in jobs)}
    results.sort(key=lambda r: order[(r["text"], r["noise"], r["level"])])
    with open(csv_path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_COLS)
        w.writeheader()
        w.writerows(csv_row(r) for r in results)

    cost = sum(r["usage"]["cost_usd"] for r in results)
    print(f"\n{len(results)}/{n} loops ok, total cost ${cost:.4f}")
    print(f"log -> {log_path.relative_to(ROOT)}   csv -> {csv_path.relative_to(ROOT)}")
    if failed:
        print("FAILED:", ", ".join(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
