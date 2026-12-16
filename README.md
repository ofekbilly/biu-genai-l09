# L09 — Translation-Loop Evals: Does Meaning Survive EN → FR → HE → EN?

> **Individual (solo) submission:** I completed this assignment individually, not in pairs or as part of a team.
>
> **Course context:** בינה מלאכותית יוצרת (Generative AI), תרגול 09 (Tirgul 09). A lab on **evaluating** LLM pipelines: blind sub-agents, noise injection, an independent LLM judge, blind human labels, confusion matrices and a paired permutation A/B test.

A short English psychology text is pushed through three **blind** translation sub-agents: English → French → Hebrew → English. An **independent judge** then asks one question: *did the meaning survive?* Controlled character and word noise is injected first to measure how sensitive the loop is. I then test whether the automatic metrics (and the judge) can be trusted at all.

## Architecture

```mermaid
flowchart LR
    T["texts/t*.txt<br/>(original EN)"] --> N["noise.py<br/>char / word, seed 42"]
    N --> FR["translator-fr<br/>haiku · EN→FR"]
    FR --> HE["translator-he<br/>haiku · FR→HE"]
    HE --> EN["translator-en<br/>haiku · HE→EN"]
    EN --> JT["judge_tools.py<br/>levenshtein_sim · cosine_sim"]
    T --> JT
    JT --> J["judge (isolated)<br/>sonnet · 5-point rubric → JSON"]
    T --> J
    EN --> J
    J --> R["runs/log-V.jsonl<br/>results/V.csv"]
```

- **Each arrow is a fresh, isolated `claude -p` process** (`claude_cli.py`): no tools, no MCP servers, no project settings, no saved session, and it runs in an empty scratch folder.
- **Translators** see only the previous hop's output, never the original.
- **The judge** sees only ORIGINAL, FINAL and the `judge_tools.py` metrics, never the middle steps.

## Repository layout

```
Tirgul09/
├── .claude/agents/              # Claude Code sub-agent definitions (YAML + prompt)
│   ├── translator-fr.md  translator-he.md  translator-en.md  judge.md
├── versions/
│   ├── A/translator-{fr,he,en}.md   # Version A: minimal "translate only" prompts
│   ├── B/translator-{fr,he,en}.md   # Version B: ROLE/TASK/FORMAT + silent entity checklist
│   └── judge.md                     # judge prompt body (shared by A and B)
├── texts/t1.txt … t4.txt        # 4 psychology test texts
├── noise.py                     # Step 5 — deterministic char/word noise (stdlib only)
├── judge_tools.py               # Step 6 — levenshtein_sim, cosine_sim/cosine_dist (WDAC fallback → null)
├── claude_cli.py                # isolated `claude -p` wrapper: retry/backoff, JSON extraction
├── run_loop.py                  # Step 8 — orchestrator: 4 texts × 5 noise conditions, 4 workers
├── plot.py                      # Step 9 — sensitivity plot per version
├── make_human.py                # Step 10A — blind human-labelling sheet (seed 1)
├── confusion.py                 # Step 10B — confusion matrices vs. human labels
├── ab_test.py                   # Step 11 — paired sign-flip permutation test
├── runs/
│   ├── t1-loop.md               # Step 4 — blind loop vs. same-session context leak
│   └── log-A.jsonl  log-B.jsonl # every intermediate text + judge verdict, 1 line per loop
├── results/
│   ├── A.csv  B.csv             # per-loop metrics, tokens, cost, seconds
│   ├── noise-A.png  noise-B.png # sensitivity plots
│   ├── human.csv                # 10 blind human labels
│   ├── confusion.md  confusion.png
│   └── ab.md                    # A/B permutation test report
├── screenshots/                 # 5 checkpoint screenshots (embedded below)
├── evals.md                     # Step 12 — final reflection + 10/90 cost audit
└── README.md
```

## How to reproduce

Requires [uv](https://docs.astral.sh/uv/) and an authenticated [Claude Code](https://claude.com/claude-code) CLI (`claude`) on `PATH`. All files are UTF-8.

```bash
# Step 5 — noise (deterministic: same seed → same output)
python -m uv run noise.py texts/t4.txt --type char --level 0.2 --seed 42
python -m uv run noise.py texts/t4.txt --type word --level 0.4 --seed 42

# Step 6 — similarity metrics (JSON) and the Slide 34 self-test
python -m uv run judge_tools.py FILE_A FILE_B
python -m uv run judge_tools.py --selftest

# Step 8 — 20-loop experiment per prompt version (≈ 5 min, ≈ $0.15 each)
python -m uv run run_loop.py --version A
python -m uv run run_loop.py --version B

# Step 9 — sensitivity plots
python -m uv run plot.py --version A
python -m uv run plot.py --version B

# Step 10 — blind labelling sheet, then confusion matrices (after filling human_kept)
python -m uv run make_human.py
python -m uv run confusion.py

# Step 11 — paired permutation A/B test
python -m uv run ab_test.py
```

## Key findings, analysis and insights

### 1. Context leakage: blind sub-agents vs. same session ([runs/t1-loop.md](runs/t1-loop.md))
- **Blind loop:** with each hop in its own clean context, `t1` came back with **12 wording changes** and the same meaning ("assessed" → "tested", "low-cost" → "inexpensive", "performance" → "achievement", …).
- **Same session:** translating the same Hebrew back in the main session, where the original was already in context, gave **0 changes**. It was a **100% copy** of the original.
- **Why it matters:** the model did not translate. It recalled the original. Only isolated sub-agents measure real semantic drift.

### 2. Noise sensitivity ([results/noise-A.png](results/noise-A.png) · [results/noise-B.png](results/noise-B.png))

| Version A | Version B |
|---|---|
| ![Noise sensitivity, Version A](results/noise-A.png) | ![Noise sensitivity, Version B](results/noise-B.png) |

- **Word noise is far worse than character noise.** At 20% word noise, the judge score falls from **0.80 to 0.20** (normalized) for Version A. Character noise at 20% only drops it to 0.70.
- **Why:** Haiku repairs typos easily ("Mxrch" → "March"). But when a whole word is replaced ("did *penguin* find", "Dr. *Sandwich Volcano*"), it has to guess. The guess becomes "fact" and survives French and Hebrew.
- **Levenshtein stays misleadingly flat** (**0.78 → 0.67**), because most of the surface characters still line up even when the meaning has collapsed.

### 3. Human evaluation and confusion matrices ([results/confusion.md](results/confusion.md))

![Confusion matrices: judge agent vs. Levenshtein baseline](results/confusion.png)

- **Agreement with humans:** on 10 blind human labels, the **LLM judge reaches 90% accuracy** (precision 86%, recall 100%). The **`levenshtein_sim ≥ 0.75` baseline reaches only 50%**: row_10 sits exactly at 0.7500, and with a strict `>` it would be 60%.
- **The judge's one false positive is `row_05`.** The final text renamed *Dr. Talia Brenner* → *"Talai Bagnioner"* and *Marcus Ellery* → *"Markus Elro"*. The judge itself set `names_ok: false` and gave score 2, yet returned `meaning_preserved: true`, breaking its own rubric ("one changed name breaks the meaning").
- **String similarity fails both ways:**
  - It rejects faithful paraphrases of the idiom-heavy text (row_02, row_06 ≈ 0.59).
  - It accepts word-noise output (row_10 = 0.75).
- **`cosine_sim` was unavailable:** Windows Application Control (WDAC) blocks the `torch`, `sklearn` and `model2vec_rs` DLLs. Per Slide 41, it is reported as `null`.

### 4. Paired permutation A/B test ([results/ab.md](results/ab.md))
- **Setup:** H₀ is *version B is not better than version A*. The test uses 15 matched (text, noise, level) pairs and 10,000 sign flips with `random.seed(0)`.
- **judge_score:** 2.80 → 2.87, **p = 0.4926** (effect size +0.10), so I **fail to reject H₀**. Version B's silent entity checklist did not measurably improve preserved meaning.
- **levenshtein_sim:** 0.728 → 0.749, **p = 0.0404** (effect size +0.49). The surface wording is slightly closer to the original. This is borderline after testing two metrics, and it is the metric that Section 3 showed to be unreliable.

### 5. The 10/90 engineering audit ([evals.md](evals.md))
- **Result:** of about **$0.32** in measured API cost across 148 calls, the actual product (Version A's 48 translator calls) is about **$0.019, roughly 6%**. The other **~94%** went to evaluation: the Sonnet judge, the full Version B A/B run, the per-call calibration and the Step 4/7 checks.
- **Why the judge dominates:** each Sonnet judge call costs about $0.0073, roughly 20× a Haiku translator call (about $0.0004).
- **Full analysis:** see **[evals.md](evals.md)** for the token-level breakdown, when each metric lies, the limits, and next steps.

### Known limitations
- **API refusals:** 8 of 40 loops were refused by the API usage-policy classifier (`[bio]`, all at `0.4` noise), so the `word 0.4` cells are nearly empty.
- **Small sample:** 4 texts, 1 seed, 1 human annotator.
- **Unreliable Hebrew hop:** in one calibration loop, the FR→HE hop answered in Arabic.

Details are in [evals.md §5](evals.md#5-limits).

## Checkpoint screenshots

**Checkpoint 1 (Step 4).** Blind sub-agent loop vs. same-session context leak ([runs/t1-loop.md](runs/t1-loop.md)): 12 wording changes in the blind round trip, 0 in the same-session translation.

![Checkpoint 1 — blind loop vs. context leak](screenshots/step04-checkpoint1.png)

**Checkpoint 2 (Steps 6–7).** The `judge_tools.py` Levenshtein paradox: the broken R3 scores **0.76**, above the valid paraphrase R1 at **0.73**. The independent Sonnet QA judge still catches the flipped meaning: `score: 1`, `negation_ok: false`, `names_ok: false`.

![Checkpoint 2 — Levenshtein paradox and independent judge](screenshots/step06-07-checkpoint2.png)

**Checkpoint 3 (Steps 8–9).** The 20-loop orchestrator run ([results/A.csv](results/A.csv)) and the sensitivity plot ([results/noise-A.png](results/noise-A.png)).

![Checkpoint 3 — orchestrator run and sensitivity plot](screenshots/step08-09-checkpoint3.png)

**Checkpoint 4 (Step 10).** Blind human labelling ([results/human.csv](results/human.csv)) and the confusion matrices ([results/confusion.md](results/confusion.md), [results/confusion.png](results/confusion.png)).

![Checkpoint 4 — human labels and confusion matrices](screenshots/step10-checkpoint4.png)

**Checkpoint 5 (Step 11).** The Version B experiment ([results/B.csv](results/B.csv)) and the paired permutation A/B test ([results/ab.md](results/ab.md)).

![Checkpoint 5 — Version B and A/B test](screenshots/step11-checkpoint5.png)
