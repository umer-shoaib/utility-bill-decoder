# Benchmark — training bills only (final configuration: OpenAI only, 2026-12-06)

Command (from `source/backend`): `python -m app.cli benchmark --train-dir ../data/train --experiments E02,E04,E05,E09`
Raw output: `benchmark.json`. Labels: `data/train/labels/level1_labels.json` (hand-made from the 5 training images,
evaluation only). Scoring methodology is ours, not the official one: exact match per Level 1 field (numbers compared
numerically; a correct null counts as correct), `charges`/`taxes` compared as multisets of (type, amount); history =
month→units pairs matched against the 62 labelled history months.

Configuration: primary `gpt-5-mini`, second reader `gpt-4.1-mini`, tie-breaker `gpt-5-mini` on an enhanced image copy,
crop verifier `gpt-5-mini`, local PaddleOCR PP-OCRv5 mobile (CPU).

| Exp | Configuration | Level 1 fields | Line-item P / R | History months | Unresolved fields after run |
|---|---|---|---|---|---|
| E02 | primary only, one full-image call | 88/90 | 1.00 / 1.00 | 32/62 | n/a |
| E04 | primary + second reader, no OCR, no extra rounds | 88/90 | 0.95 / 1.00 | 61/62 | 9 |
| E05 | + OCR evidence, no extra rounds | 88/90 | 0.95 / 1.00 | 60/62 | 9 |
| **E09** | **complete pipeline (+ tie-breaker + guarded crop re-check)** | **89/90** | **1.00 / 1.00** | **61/62** | **1** |

Observations
* The two models fail differently: `gpt-5-mini` reads K-Electric bar charts perfectly (13/13 months) but returns an
  empty history for the LESCO/IESCO tables; `gpt-4.1-mini` reads those tables correctly but is weaker on KE charts.
  Per-month voting where only readers that returned a table get a vote combines the strengths (32/62 → 61/62).
* Generic fixes found by this benchmark (tests included): empty history is not a vote; an empty charge list cannot be
  out-voted by OCR credit; unlabelled (misaligned) amounts are never emitted as charge lines.
* Remaining miss: KESC_0004 `payable_after_due_date` printed "Rs.0" → two readers returned blank → null.
* For reference, an earlier configuration with Gemini Flash-Lite models reached 90/90 and 62/62
  (`model_screening_allowed.txt`); Gemini is no longer used by the code.
* Sample size: 5 bills / 90 fields / 62 history months — regression checks only, not a test-accuracy estimate.
