# Step 10 — Judges vs. blind human labels (Version A)

10 blind-labelled loops; **Positive = meaning kept** (`human_kept = yes`).

> `cosine_sim` is null for every loop: Windows Application Control (WDAC) blocks the native DLLs of torch / sklearn / model2vec_rs, so no local embedding model can load. The automated similarity baseline is therefore **`levenshtein_sim >= 0.75`** instead of `cosine_sim >= 0.85`.

| Classifier | TP | FP | FN | TN | Accuracy | Precision | Recall |
|---|---|---|---|---|---|---|---|
| Judge agent (`meaning_preserved`) | 6 | 1 | 0 | 3 | 90% | 86% | 100% |
| `levenshtein_sim >= 0.75` | 3 | 2 | 3 | 2 | 50% | 60% | 50% |

## Per-row detail

| id | condition | human | judge | score | levenshtein_sim | lev ≥ 0.75 |
|---|---|---|---|---|---|---|
| row_01 | word 0.2 | no | no | 1 | 0.5283 | no |
| row_02 | char 0.2 | yes | yes | 4 | 0.5851 | no |
| row_03 | char 0.4 | yes | yes | 3 | 0.8211 | yes |
| row_04 | none 0.0 | yes | yes | 4 | 0.9036 | yes |
| row_05 | char 0.2 | no | yes | 2 | 0.8061 | yes |
| row_06 | none 0.0 | yes | yes | 4 | 0.5897 | no |
| row_07 | word 0.2 | no | no | 1 | 0.6808 | no |
| row_08 | char 0.2 | yes | yes | 5 | 0.7802 | yes |
| row_09 | char 0.4 | yes | yes | 4 | 0.6224 | no |
| row_10 | word 0.2 | no | no | 1 | 0.7500 | yes |

## Which judge agrees more with the humans?

**The LLM judge**: 90% accuracy for the judge agent vs 50% for `levenshtein_sim >= 0.75`. The judge has no false negatives (recall 100%); the string baseline misses kept meaning (FN: row_02, row_06, row_09) and passes broken text (FP: row_05, row_10). Note: row_10 sits exactly at 0.7500, so `>=` counts it as kept; with a strict `>` the baseline would reach 60%.

## Error analysis

**Judge false positive — row_05.** The final text turned *Dr. Talia Brenner* into *Dr. Talai Bagnioner*, *Dr. Marcus Ellery* into *Dr. Markus Elro* and *Harwick* into *Arwick*. The judge itself set `names_ok: false` and gave score 2, yet still returned `meaning_preserved: true` — violating its own rubric line *"one lost 'not' or changed name breaks the meaning"*. The human correctly said *no*: a report about the wrong researchers is not the same report.

**Why string similarity fails.**

- *Paraphrases (row_02, row_06):* the idiom-heavy therapy text comes back with different but equivalent wording (*on pins and needles* → *on edge*, *get things off my chest* → *open up*). Meaning is kept, but character edit distance is large, so `levenshtein_sim` ≈ 0.59 → false negatives. row_09 (0.62) fails the same way.
- *Word noise (row_10):* the output keeps the original's skeleton (date, *120 adult volunteers*, *7 hours*, sentence order) while inserting *banana a sandwich umbrella* and *did not penguin find*. Most characters still line up, so `levenshtein_sim` = 0.75 clears the threshold → false positive. row_05 (garbled names, 0.81) slips through for the same reason.
- Character overlap measures *surface form*, not *meaning*: a semantic rubric (names, numbers, negations, invention) is what separates these cases.
