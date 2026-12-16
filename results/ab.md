# Step 11 — Paired permutation A/B test: Version B vs Version A

**H0:** version B is not better than version A (H1: mean paired difference B − A > 0).

- Matched pairs (same text, noise, level; completed in both runs): **15** of 20 grid cells
- Unmatched cells (loop refused/failed in A, B or both): t1 word 0.4, t2 char 0.4, t2 word 0.4, t3 word 0.4, t4 word 0.4
- Test: one-sided paired sign-flip permutation, 10,000 permutations, `random.seed(0)`; p = #(perm mean diff ≥ observed) / 10,000
- Effect size = mean diff / sample SD of paired differences

| Metric | n | Mean A | Mean B | Mean diff (B−A) | One-sided p | Effect size |
|---|---|---|---|---|---|---|
| judge_score (1-5) | 15 | 2.8000 | 2.8667 | +0.0667 | 0.4926 | +0.095 |
| levenshtein_sim | 15 | 0.7281 | 0.7492 | +0.0211 | 0.0404 | +0.493 |
| cosine_sim | – | – | – | – | – | N/A (WDAC blocked) |

> cosine_sim: N/A (WDAC blocked) — Windows Application Control blocks the torch / sklearn / model2vec_rs DLLs, so no embedding model can load.

## Conclusion

Version B significantly improves levenshtein_sim (p = 0.0404) but not judge_score (p = 0.4926), so for judge_score we fail to reject H0: no statistically significant improvement in judged meaning preservation was proven on these 15 pairs.
