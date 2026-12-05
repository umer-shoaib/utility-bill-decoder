# Development trajectory (LLM-assisted build log)

Coding agent: Claude Code (VS Code) — model Claude Opus 5.5. The agent's hidden reasoning is not
available and is not reproduced; this log records the actual actions, findings and decisions taken
during the session, in order. Exact user prompts are in `coding_prompts.md`; every runtime model call
(prompts and responses) is in `logs/trace-*.jsonl`.

## 2026-12-05 evening (PKT) — analysis
1. Read the participant guide (.docx → text), the user's master prompt, the announcement e-mail,
   `level1.csv` (10 rows) / `level2.csv` (120 rows) templates and viewed all 5 training images.
2. Reported: deliverables, ~24 h remaining, layout edge cases per training bill (KE standard, KE net
   metering with 4 registers, IESCO summary layout with unsigned subsidy and separate FPA, LESCO tilted
   photos with CR payable / "NOT TO BE PAID" / "39411 / 2" arrears), gaps (guide's KESC_0008 JSON is
   truncated → no ground truth), and asked 5 questions (API key, scope, location, submission, labels).
3. User: full stack as written; create `utility-bill-decoder/`; labels allowed. Keys moved to a
   git-ignored `.env`.

## 2026-12-05/06 night — foundation and model selection
4. Gemini key smoke test: free tier; `gemini-2.5-pro` retired (404), Gemini-4 pro-class quota 0 (429).
   User then supplied a paid OpenAI key → design deviation D1 (OpenAI primary, Gemini secondary).
5. Built config, cache, tracing, OpenAI/Gemini adapter, printed-value parsers, official Level 1 schema
   (Decimal-preserving JSON), canonical extraction schema (printed text + section for every line),
   provider-aware extraction prompt, Level 1 mapper.
6. First real run (KESC_0008, gpt-5.5) matched the hand-read values on all 18 fields.
7. Wrote training labels from zoomed crops of the 5 training images (evaluation only).
   Decision recorded: IESCO "Total FPA" is a real fpa charge (Grand Total = Current Bill + FPA).
8. Screened 5 models on the training bills (single call each; `reports/model_screening.md`):
   gpt-6.2-sol 90/90 fields (history 60/62), gemini-3.5-flash 90/90 (62/62), gemini-4-hydrogen 90/90
   (62/62), gpt-5.4 89/90, gpt-5.5 88/90 → primary gpt-6.2-sol, secondary gemini-3.5-flash.
9. PaddleOCR 3.8 CPU: first run crashed (oneDNN `ConvertPirAttribute2RuntimeAttribute` on Windows) →
   fixed with `enable_mkldnn=False`; ~70-120 s per bill; text quality good enough to confirm numbers.

## 2026-12-06 early morning — verification, reasoning, API, UI
10. Implemented rules, consensus (votes + OCR support + rule balance), targeted crop resolver,
    classification/profiles, LangGraph graph with bounded tie-break/verify rounds, SQLite persistence,
    batch/CSV writer + validator, benchmark runner, CLI.
11. Implemented Level 2: facts layer, Q1–Q12 tools, forecasting (MA3, weighted, seasonal naive,
    ensemble, rolling backtest), LLM polish with numeric verification, chat router.
12. Reviewed all 60 training answers by hand. Fixes made:
    * payment history was taken from the primary reader only → IESCO July billed amount was missing
      (primary null, Gemini "566") → added per-cell consensus for payment tables;
    * Q7 mixed June 2026 (current) with Jul/Aug 2025 on a 13-month KE history → seasons now use the 12
      history months before the bill;
    * net-metered bill without a single units figure → answers now cite the printed registers;
    * polish step once added an unsupported claim ("no billed amount shown") → prompt now forbids
      adding claims not in the draft; dates written in words.
13. FastAPI routes + job manager; Next.js + Tailwind + shadcn/ui + Recharts dashboard
    (Overview, Charges, History, Verification, Ask AI, Export).
14. First test batch hit Gemini free-tier **20 requests/day** limit for gemini-3.5-flash; the 429 was
    being retried as transient. Fixes: daily-quota 429 is now a permanent error; per-role fallback
    models (secondary → OpenAI gpt-5.4); secondary switched to gemini-4-hydrogen (90/90 in screening);
    tie-breaker gemini-2.5-flash. Batch restarted (cached primary/OCR results reused).
15. Final test batch (run 2, cached calls): 10/10 bills, 0 unresolved, 120/120 verified answers, both CSVs
    validated. Review of the outputs found two generic gaps, fixed in code (no output edited by hand):
    * legacy LESCO layout prints Current Bill without FPA and adds "Total FPA" to the payable → consistency
      rules now account for a separately printed Total FPA (were false alarms; values were already correct);
    * Q3 did not attach the FPA reference month when it is printed only in an FPA note → the tool now uses the
      single FPA month printed anywhere on the bill and says where it came from.
16. Labelled benchmark on training bills (E02/E04/E05/E09): every configuration 90/90 Level 1 fields;
    complete pipeline E09 also 62/62 history months and 0 unresolved disputes (`reports/benchmark.md`).
17. Headless-browser UI smoke test (Playwright) against the real backend: all tabs, chat, export panel; no
    console errors (`reports/ui_smoke/`). Exported the sanitised API interaction history
    (`ai_usage/api_interactions.jsonl`, 118 real calls) and verified no API key appears anywhere outside `.env`.
