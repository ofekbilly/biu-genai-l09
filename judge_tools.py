# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""judge_tools.py - similarity metrics for the L09 translation-loop judge.

Usage:
  python -m uv run judge_tools.py FILE_A FILE_B   -> JSON metrics
  python -m uv run judge_tools.py --selftest      -> Slide 34 comparison table

levenshtein_sim: exact standard-library Levenshtein (no DLLs, same values as
rapidfuzz). cosine_sim / cosine_dist: neural sentence embeddings. On this
machine Windows Application Control (WDAC) blocks the native DLLs of torch,
sklearn and model2vec_rs, so per the Slide 41 fallback they return None
(JSON null) instead of crashing the pipeline.
"""
import json
import math
import sys

COSINE_NOTE = ("cosine embeddings unavailable: Windows Application Control "
               "(WDAC) policy blocks torch/sklearn/model2vec_rs DLLs")


def levenshtein_distance(a: str, b: str) -> int:
    """Classic dynamic-programming edit distance (insert/delete/substitute = 1)."""
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def levenshtein_sim(a: str, b: str) -> float:
    """1 - distance / max(len(a), len(b)); identical (incl. empty) strings -> 1.0."""
    longest = max(len(a), len(b))
    if longest == 0:
        return 1.0
    return 1 - levenshtein_distance(a, b) / longest


_encoder = None
_encoder_tried = False


def _get_encoder():
    """Try local embedding backends once; return encode(list[str]) or None."""
    global _encoder, _encoder_tried
    if _encoder_tried:
        return _encoder
    _encoder_tried = True
    try:  # full model, if an unblocked install exists
        from sentence_transformers import SentenceTransformer
        m = SentenceTransformer("all-MiniLM-L6-v2")
        _encoder = lambda texts: [list(map(float, v)) for v in m.encode(texts)]
        return _encoder
    except Exception:  # ImportError, or OSError from a WDAC-blocked DLL
        pass
    try:  # Slide 41 lightweight alternative
        from model2vec import StaticModel
        m = StaticModel.from_pretrained("minishlab/potion-base-8M")
        _encoder = lambda texts: [list(map(float, v)) for v in m.encode(texts)]
        return _encoder
    except Exception:
        pass
    return None


def cosine_sim(a: str, b: str):
    """Cosine similarity of sentence embeddings, or None if no backend loads."""
    enc = _get_encoder()
    if enc is None:
        return None
    va, vb = enc([a, b])
    dot = sum(x * y for x, y in zip(va, vb))
    norm = math.sqrt(sum(x * x for x in va)) * math.sqrt(sum(y * y for y in vb))
    return dot / norm if norm else 0.0


def cosine_dist(a: str, b: str):
    """1 - cosine_sim, or None when embeddings are unavailable."""
    s = cosine_sim(a, b)
    return None if s is None else 1 - s


def metrics(a: str, b: str) -> dict:
    cs = cosine_sim(a, b)
    return {
        "levenshtein_sim": round(levenshtein_sim(a, b), 4),
        "cosine_sim": None if cs is None else round(cs, 4),
        "cosine_dist": None if cs is None else round(1 - cs, 4),
    }


ORIG = "Dr. Cohen did not approve the budget for 2025, because the report arrived late."
R1 = "Dr. Cohen did not approve the 2025 budget because the report came late."
R3 = "Dr. Kahn approved the budget for 2025, although the report arrived late."


def selftest() -> None:
    rows = [("ORIG vs R1", "valid paraphrase", R1, 0.73),
            ("ORIG vs R3", "broken (name, negation)", R3, 0.76)]
    print(f"{'pair':<12}{'kind':<26}{'lev_sim':>8}{'expect':>8}{'cos_sim':>9}  check")
    print("-" * 70)
    for name, kind, text, expect in rows:
        m = metrics(ORIG, text)
        cs = "null" if m["cosine_sim"] is None else f"{m['cosine_sim']:.2f}"
        ok = "OK" if abs(m["levenshtein_sim"] - expect) < 0.01 else "MISMATCH"
        print(f"{name:<12}{kind:<26}{m['levenshtein_sim']:>8.4f}{expect:>8.2f}{cs:>9}  {ok}")
    paradox = levenshtein_sim(ORIG, R3) > levenshtein_sim(ORIG, R1)
    print(f"\nParadox reproduced (broken R3 scores higher than valid R1): {paradox}")
    if cosine_sim(ORIG, R1) is None:
        print(f"Note: {COSINE_NOTE}.")


def main(argv) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if argv == ["--selftest"]:
        selftest()
        return 0
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    texts = []
    for path in argv:
        with open(path, encoding="utf-8") as f:
            texts.append(f.read().strip())
    print(json.dumps(metrics(*texts)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
