# Benchmark — training bills only (final configuration, 2026-12-06)

Command (from `source/backend`): `python -m app.cli benchmark --train-dir ../data/train --experiments E02,E04,E05,E09`
Raw output: `benchmark.json`. Labels: `data/train/labels/level1_labels.json` (hand-made from the 5 training images,
evaluation only). Scoring methodology is ours, not the official one: exact match per Level 1 field (numbers compared
numerically; a correct null counts as correct), `charges`/`taxes` compared as multisets of (type, amount); history =
month→units pairs matched against the 62 labelled history months.

Configuration (allowed models only): primary `gemini:gemini-3.5-flash-lite`, independent secondary `openai:gpt-5-mini`,
tie-breaker `gemini:gemini-3.1-flash-lite`, crop verifier `openai:gpt-5-mini`, local PaddleOCR PP-OCRv5 mobile (CPU).

| Exp | Configuration | Level 1 fields | Line-item P / R | Missing | Hallucinated | History months | Unresolved after run |
|---|---|---|---|---|---|---|---|
| E02 | primary only, one full-image call | 90/90 | 1.00 / 1.00 | 0 | 0 | 62/62 | n/a |
| E04 | primary + secondary consensus, no OCR, no extra rounds | 90/90 | 1.00 / 1.00 | 0 | 0 | 62/62 | LESCO_0005 tariff; LESCO_0006 sanctioned_load_kw |
| E05 | + OCR evidence, no extra rounds | 90/90 | 1.00 / 1.00 | 0 | 0 | 62/62 | same 2 |
| **E09** | **complete pipeline (+ tie-breaker + guarded crop re-check)** | **90/90** | **1.00 / 1.00** | **0** | **0** | **62/62** | **none** |

Single-call screening of allowed models (`model_screening_allowed.txt`):

| Model | Level 1 fields | History months | Typical errors |
|---|---|---|---|
| gemini-3.5-flash-lite | 88/90 | 62/62 | IESCO combined "Taxes" line kept as item (fixed generically in the mapper); "NOT TO BE PAID" panel read as 0 |
| gemini-3.1-flash-lite | 88/90 | 62/62 | late-payable panel on KE net-metering and LESCO credit bills |
| gpt-5-mini | 88/90 | 53/62 | taxes/current-bill row misalignment on a tilted photo; sanctioned load missed |
| gpt-4.1-mini | 84/90 | 53/62 | several row misalignments |

Observations
* E02 reaches 90/90 only after the generic mapper rules added during this benchmark (combined "Taxes" summary line,
  "NOT TO BE PAID" late panel, single-register units on multi-register bills); before them it was 88/90.
* The verification layers resolve every disagreement on the training set (E09: 0 unresolved). On the test set
  they caught a shared copying error (two readers put the current-bill amount into Taxes) — handled by the
  plausibility rule and the guard that a re-check may never make the bill's arithmetic less consistent.
* Sample size is 5 bills / 90 fields / 62 history months: these numbers cannot estimate test accuracy.
  Test bills were never labelled or tuned on.
* Earlier development used other (non-allowed) models; that history is kept in `model_screening.md` and
  `ai_usage/trajectory.md` for transparency only.
