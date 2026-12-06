# IMPLEMENTATION_STATUS

Living status of the master plan (`ai_usage/master_prompt.md`). Times PKT. ✅ done · 🟡 partial · ➖ deferred.
Last update: 2026-12-06 (final).

## Environment (actual, tested)
- Windows 11, Python 3.12.8 (venv `source/.venv`), Node.js 22.17.1 / npm 10.9.2
- OpenAI only, allowed models (enforced allow-list): primary `gpt-5-mini`, second reader `gpt-4.1-mini`,
  tie-breaker `gpt-5-mini` (enhanced image), crop verifier + Level 2 wording `gpt-5-mini`, fallback `gpt-4.1-mini`
- PaddleOCR 3.8.0 / PaddlePaddle 3.3.1 CPU, `enable_mkldnn=False`

## Deviations from the master prompt
| # | Master prompt | Actual | Reason |
|---|---|---|---|
| D1 | Gemini Pro primary + Gemini Flash secondary; no OpenAI | OpenAI only: gpt-5-mini + gpt-4.1-mini | Submission site allows only listed models; user decided not to use Gemini |
| D2 | OCR as a parallel extractor + custom parser | OCR used as independent evidence (number/text index) and crop anchors | Better value per hour |
| D3 | SSE job events, React Flow, two-bill comparison, Urdu explanations | not implemented (optional P1/P2) | time |

## Milestones
| ID | Task | Status | Evidence |
|---|---|---|---|
| M01 | Foundation, config, schemas, LLM adapters, smoke tests | ✅ | `python -m app.cli models`; `tests/test_infra.py` |
| M02 | Ingestion/preprocessing + crops with coordinate mapping | ✅ | `app/preprocessing/*` |
| M03 | Classification/routing + profiles | ✅ | `app/classification`, `configs/profiles/profiles.yaml` |
| M04 | Local PaddleOCR + evidence index | ✅ | `app/ocr/*` |
| M05 | Vision extraction (structured, provider-aware prompt, retries, fallbacks) | ✅ | `prompts/extraction/full_image_v1.md` |
| M06 | LangGraph consensus + rules + tie-break + targeted crop verification | ✅ | `app/workflows/extraction_graph.py`, `app/verification/*` |
| M07 | SQLite + JSON cache (content-addressed, fresh mode) | ✅ | `cache/` (git-ignored, reproducible) |
| M08 | Level 1 exporter + validation | ✅ | `output/level1.csv` (10 rows, validated) |
| M09 | Level 2 tools + verified LLM wording + chat router | ✅ | `output/level2.csv` (120 rows, 120/120 verified) |
| M10 | Forecasting + simulation | ✅ | `app/forecasting/forecast.py`, Q10/Q12 tools |
| M11 | FastAPI | ✅ | `app/main.py`, `app/api/*`, `tests/test_api.py` |
| M12 | Next.js UI | ✅ | browser smoke test `python -m app.benchmarks.ui_smoke ../reports/ui_smoke` — no console errors |
| M13 | Benchmark + tests | ✅ | `reports/benchmark.md`; 87 tests pass |
| M14 | README, env example, pins, AI usage, trajectory, packaging | ✅ | ZIP built by `tools/package_submission.py`; demo video optional (user) |

## Test / run log
- `python -m pytest -q` → 87 passed (latest).
- `python -m app.cli batch …` (final, allowed models) → 10/10 bills, all rules pass, full histories, 1 field flagged uncertain, 120/120 verified answers, "Both CSV files written and validated." (`logs/batch_final.log`)
- `python -m app.cli benchmark … E02,E04,E05,E09` → E09 89/90 fields, 61/62 history months, 1 unresolved (OpenAI-only).
- `pip install --dry-run -r backend/requirements.txt` in a fresh venv → resolves.
- `npx tsc --noEmit`, `npm run lint` → clean.

## Remaining manual steps
1. Rebuild the ZIP after adding the demo: `source/.venv/Scripts/python source/tools/package_submission.py ../your-submission.zip`.
2. Optional: record demo video ≤ 3 min into `demo/demo.mp4`.
3. Submit at app-challenge.10pearls.com/submit before Sunday 6 Dec 2026 11:59 PM PKT (not automated).
4. Rotate the OpenAI and Gemini keys after the challenge (they were pasted into the chat).
