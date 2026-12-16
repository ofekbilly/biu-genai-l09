# L09 — Evals: does meaning survive EN → FR → HE → EN?

## 1. Setup
- **Sub-agents:** `translator-fr` (EN→FR), `translator-he` (FR→HE), `translator-en` (HE→EN), all on **haiku**, plus an independent `judge` on **sonnet**. Each step is a separate, isolated `claude -p` process with no tools, no project context and no shared session, so a hop sees **only** the previous hop's output.
- **Prompts:** Version A is a one-line "translate, output only the translation" prompt per hop. Version B is a ROLE / TASK / FORMAT prompt: "silently list names, numbers, dates, negations → translate → check each survived". The judge prompt is the same for both (`versions/judge.md`).
- **Texts:** `texts/t1.txt`..`t4.txt`, 4 psychology texts: t1 a mindfulness RCT abstract, t2 a loneliness survey report, t3 an idiom-heavy therapy monologue, t4 a sleep study dense in names, dates and numbers.
- **Noise grid:** `none 0`, `char 0.2`, `char 0.4`, `word 0.2`, `word 0.4`, with `seed=42`. Noise is applied **before** `translator-fr` only (`noise.py`).
- **Metrics:** `levenshtein_sim` (`judge_tools.py`), `cosine_sim` (null, see §5), and the judge's `score` (1–5) and `meaning_preserved`.

## 2. Results
Raw data: [A.csv](results/A.csv) · [B.csv](results/B.csv). Plots: [noise-A.png](results/noise-A.png) · [noise-B.png](results/noise-B.png). Human check: [confusion.md](results/confusion.md). Significance: [ab.md](results/ab.md).

| Condition | n A / B | judge A | judge B | lev A | lev B | meaning kept A | meaning kept B |
|---|---|---|---|---|---|---|---|
| none 0.0 | 4 / 4 | 4.00 | 3.75 | 0.778 | 0.794 | 4/4 | 4/4 |
| char 0.2 | 4 / 4 | 3.50 | 3.75 | 0.743 | 0.777 | 3/4 | 4/4 |
| char 0.4 | 3 / 4 | 2.67 | 3.00 | 0.726 | 0.729 | 2/3 | 3/4 |
| word 0.2 | 4 / 4 | 1.00 | 1.25 | 0.665 | 0.701 | 0/4 | 0/4 |
| word 0.4 | 1 / 0 | 2.00 | – | 0.593 | – | 0/1 | – |

**Headline findings:**
- **Word noise destroys meaning, but character noise mostly doesn't:**
  - At 20%, the judge gives 1.0–1.25 for word noise. Haiku invents content for words that were replaced, and the invention survives three hops.
  - Character typos are mostly repaired.
- **Humans:** the judge agrees with 10 blind human labels **90%** of the time, vs **50%** for `levenshtein_sim ≥ 0.75`.
- **A/B, 15 matched pairs:**
  - B's gain on the judge score is not significant (p = 0.49), so we fail to reject H0.
  - B's gain on Levenshtein is small (+0.021, p = 0.040), which is borderline after testing 2 metrics.

## 3. When does each metric lie?
- **`levenshtein_sim`:** it scores broken translations high when the surface characters survive, and penalizes valid paraphrases.
  - row_10 (word noise, "did not penguin find") scores 0.75.
  - Faithful idiom paraphrases score only 0.59.
- **`cosine_sim`:** it lies when high vector overlap hides a flipped negation or a changed name ("did not approve" ≈ "approved"). It was also unavailable locally: Windows Application Control blocks the native ML DLLs (Slide 41).
- **`judge_score` / `meaning_preserved`:** they lie when the LLM judge applies its own rubric inconsistently. In row_05 it returned `meaning_preserved: true` despite `names_ok: false` (Talia Brenner → "Talai Bagnioner").

## 4. The 10/90 audit — where did the effort go?
**Exact per-loop totals:**

| Run | Loops | Input tokens | Output tokens | Cost |
|---|---|---|---|---|
| A ([A.csv](results/A.csv)) | 16 | 67,238 | 31,237 | **$0.1421** |
| B ([B.csv](results/B.csv)) | 16 | 68,839 | 41,879 | **$0.1485** |

**Estimated translator/judge split:** usage was logged per loop, not per call. So I re-ran 4 calibration loops with per-call usage (12 Haiku translator calls, 4 Sonnet judge calls, $0.0337 measured). In those loops:
- **The judge took 86.9% of the cost:** $0.0073 per call, vs about $0.0004 per translator call.
- **The judge took 33.9% of the input tokens and 13.6% of the output tokens.**

Applying those shares to Version A's exact totals:

| Bucket | Calls | Tokens in / out (est.) | Cost |
|---|---|---|---|
| **Product:** Version A translators | 48 | ≈44.4k / ≈27.0k | ≈ **$0.019** |
| QA: Version A Sonnet judge | 16 | ≈22.8k / ≈4.2k | ≈ $0.124 |
| QA: full Version B A/B run (translators + judge) | 64 | 68,839 / 41,879 | $0.149 (exact) |
| QA: per-call cost calibration | 16 | 16.5k / 5.1k | $0.034 (exact) |
| QA: Step 4 blind loop (3 sub-agents) + Step 7 judge test | 4 | ≈13.3k (sub-agent total) | not reported, < $0.02 |
| **Total measured** | **148** | | **≈ $0.324**, of which QA ≈ **94%** |

Product translation work is about **6%** of the measured API cost, and evaluation is about **94%**. That is the 10/90 rule. It even understates the effort, because it leaves out the orchestrating session itself, the scripts, the plots, the human labelling and the calls that were refused (§5).

## 5. Limits
- **Small sample:** 4 texts and 1 seed (42), so n is 3–4 per cell. Most differences are within noise.
- **Few human labels:** only 10, from a single annotator, so agreement between annotators could not be measured.
- **API refusals:** 8 of the 40 loops were refused by the API's usage-policy classifier (`[bio]` flag). In Version B these were all 4 `word 0.4` loops. In Version A they were `word 0.4` for t1, t3 and t4, plus `t2 char 0.4`. The inputs were scrambled psychology text, so these look like false positives. They were not worked around. The result is that `word 0.4` has n = 1 for A and n = 0 for B, and the A/B test covers 15 of 20 cells.
- **No `cosine_sim`:** Windows Application Control (WDAC) blocks the `torch`, `sklearn` and `model2vec_rs` DLLs, so cosine similarity was null throughout.
- **Translator unreliability:** in one calibration loop, the "French→Hebrew" Haiku hop returned **Arabic** inside `<div dir="rtl">`. `run_loop.py` does not check the output language, so such slips can silently pollute a loop.

## 6. Next steps (homework)
- Scale to **≥ 6 texts**, including a Hebrew-source loop **HE → EN → FR → HE**.
- Use a noise grid of **0.0 .. 0.5 in steps of 0.1**, across 3 seeds (**42, 43, 44**).
- Collect **≥ 40 human labels from two annotators** and report inter-annotator agreement (Cohen's κ).
- Run a **threshold sweep** for `levenshtein_sim` (and `cosine_sim` once it is available) to find the best cutoff. Report ROC/PR instead of a single 0.75 cutoff.
- Add a **language-ID guard** after each hop and log usage **per call**.
- Implement the two-agent **"Catch the Fake"** debate protocol: one agent argues the final text is faithful and one hunts for the corruption. The judge decides, which should fix inconsistencies like row_05.
