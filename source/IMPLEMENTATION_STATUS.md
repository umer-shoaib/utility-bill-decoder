# IMPLEMENTATION_STATUS

Living status of the master plan (`ai_usage/master_prompt.md`). Times PKT. ✅ done · 🟡 partial · ➖ deferred.
Last update: 2026-12-06 ~01:30.

## Environment (actual, tested)
- Windows 11, Python 3.12.8 (venv `source/.venv`), Node.js 22.17.1 / npm 10.9.2
- OpenAI API (paid) — primary extractor, crop verifier, Level 2 wording: `gpt-6.2-sol`; fallback reader `gpt-5.4`
- Google AI Studio Gemini API (free tier) — secondary `gemini-4-hydrogen`, tie-breaker `gemini-2.5-flash`
- PaddleOCR 3.8.0 / PaddlePaddle 3.3.1 CPU, `enable_mkldnn=False`

## Deviations from the master prompt
| # | Master prompt | Actual | Reason |
|---|---|---|---|
| D1 | Gemini Pro primary + Gemini Flash secondary; no OpenAI | OpenAI primary, Gemini secondary/tie-breaker, OpenAI fallback | Free Gemini key: no usable Pro model (404 / quota 0); user supplied paid OpenAI key |
| D2 | Secondary gemini-3.5-flash (first choice) | gemini-4-hydrogen + OpenAI gpt-5.4 fallback | gemini-3.5-flash free tier = 20 requests/day; hydrogen quota also ran out overnight → fallback used for 5 test bills |
| D3 | OCR as a parallel extractor + custom parser | OCR used as independent evidence (number/text index) and crop anchors | Better value per hour; a full rule parser per layout was not justified |
| D4 | SSE job events, React Flow, two-bill comparison, Urdu explanations | not implemented (optional P1/P2) | time |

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
| M13 | Benchmark + tests | ✅ | `reports/benchmark.md`; 79 tests pass |
| M14 | README, env example, pins, AI usage, trajectory, packaging | 🟡 | done except: git commit/push or ZIP and optional demo video (need user decision) |

## Test / run log
- `python -m pytest -q` → 79 passed (latest).
- `python -m app.cli batch …` (run 2, cached calls) → 10/10 bills, 0 unresolved, 120 answers, "Both CSV files written and validated." (`logs/batch_run2.log`)
- `python -m app.cli benchmark … E02,E04,E05,E09` → E09 90/90 fields, 62/62 history months.
- `pip install --dry-run -r backend/requirements.txt` in a fresh venv → resolves.
- `npx tsc --noEmit`, `npm run lint` → clean.

## Remaining manual steps
1. Decide GitHub (public repo) vs ZIP; commit/push or zip (`output/`, `source/`, optional `demo/`), excluding `.env`, `.venv`, `node_modules`, `.next`, `cache/`.
2. Optional: record demo video ≤ 3 min into `demo/demo.mp4`.
3. Optional: after the Gemini daily quota resets, re-run `batch --fresh` so every bill uses the Gemini secondary.
4. Submit at app-challenge.10pearls.com/submit before Sunday 6 Dec 2026 11:59 PM PKT (not automated).
5. Rotate the OpenAI and Gemini keys after the challenge (they were pasted into the chat).
