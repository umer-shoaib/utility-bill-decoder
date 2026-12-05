# Benchmark — training bills only (2026-12-06)

Command (from `source/backend`): `python -m app.cli benchmark --train-dir ../data/train --experiments E02,E04,E05,E09`
Raw output: `benchmark.json`. Labels: `data/train/labels/level1_labels.json` (hand-made from the 5 training images,
evaluation only). Scoring methodology is ours, not the official one: exact match per Level 1 field (numbers compared
numerically; correct null counts as correct), `charges`/`taxes` compared as multisets of (type, amount); history =
month→units pairs matched against the 62 labelled history months.

Configuration: primary `openai:gpt-6.2-sol`; secondary configured as `gemini:gemini-4-hydrogen`, but its free-tier
daily quota was exhausted during this run, so the **fallback secondary `openai:gpt-5.4` was used for all 5 bills**
(recorded per run). Tie-breaker `gemini:gemini-2.5-flash`. OCR PaddleOCR PP-OCRv5 mobile (CPU).
E01 (Gemini only) could not be re-run today because of the same quota; the earlier single-call screening
(`model_screening.md`) measured gemini-4-hydrogen at 90/90 fields and 62/62 history months.

| Exp | Configuration | Level 1 fields | Line-item P / R | Missing | Hallucinated | History months | Unresolved fields after run |
|---|---|---|---|---|---|---|---|
| E02 | primary only, one full-image call | 90/90 | 1.00 / 1.00 | 0 | 0 | 61/62 | n/a |
| E04 | primary + secondary consensus, no OCR, no extra rounds | 90/90 | 1.00 / 1.00 | 0 | 0 | 61/62 | IESCO_0004: tariff, usage_history; KESC_0004: usage_history |
| E05 | + OCR evidence, no extra rounds | 90/90 | 1.00 / 1.00 | 0 | 0 | 61/62 | IESCO_0004: tariff; KESC_0004: usage_history |
| **E09** | **complete pipeline (+ tie-breaker + targeted crop check)** | **90/90** | **1.00 / 1.00** | **0** | **0** | **62/62** | **none** |

Observations
* On these 5 bills the primary model alone already matches every labelled Level 1 field; the verification layers
  matter for the harder parts (bar-chart history, ambiguous tariff casing `A-1A(01)` vs `A-1a(01)`), where E09
  resolved every disagreement and fixed the remaining history error.
* OCR evidence (E05) resolved one of the three disputes on its own (a history month confirmed by printed OCR text).
* Sample size is 5 bills / 90 fields / 62 history months: these numbers cannot estimate test-set accuracy and
  should not be read as such. Test bills were never labelled or tuned on.
* Wall times are dominated by cache state (E04 made new fallback calls; later experiments reused them).
