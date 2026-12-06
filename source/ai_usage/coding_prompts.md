# Coding-agent prompts (verbatim user prompts, secrets redacted)

Coding assistant: **Claude Code** (VS Code extension), model **Claude Opus 5.5** (`claude-opus-5-5`).
The full master specification given to the agent is `Utility_Bill_AI_Master_Prompt.md` (kept alongside this file as `master_prompt.md`).

---

## Session 1 — 2026-12-05 (Saturday, PKT evening)

### Prompt 1
> hi

### Prompt 2
> so my company has launched this app challenge @"AI App Challenge — Participant Guide.docx" this docs contains the complete info
> based on that I have prepared this ai based prompt to implment this @Utility_Bill_AI_Master_Prompt.md
> this contains the dataset @dataset and this is the email that i recieved @Re_ The 10Pearls App Challenge is now LIVE!.eml
> as step 01 understand this so i can implement this as first step analyize this
> once i give you go ahead then you can proceed

*Agent action:* read guide, master prompt, email, CSV templates and the 5 training bills; produced an analysis
(deliverables, layout edge cases, gaps between spec and data, time risk) and asked 5 clarifying questions.

### Prompt 3
> 01 here is the google api details — API Key `[REDACTED]`, Name: Gemini API Key, Project: `[REDACTED]`
> 02 The scope: full stack as written
> 03 yes
> 04 ignore this for now
> 05 yes

### Prompt 4
> move the keys to .env and move the .env to gitingore

*Agent action:* wrote `source/.env` (git-ignored), root `.gitignore`, `source/.env.example` with placeholders; verified with `git check-ignore`.

### Prompt 5
> go ahead with implementation now

*Agent action:* installed `google-genai`; listed models with the key; smoke-tested. Findings: free tier;
`gemini-2.5-pro` retired for new users (404); `gemini-4-carbon`/`gemini-4-neon` free-tier quota 0 (429);
working: gemini-2.5-flash, gemini-3.5/3.6/3.7/3.8-flash, gemini-4-hydrogen, flash-lite models.

### Prompt 6
> one small change — i dont have the paid gemini key as alternative but i do have the paid open api key
> copied from https://platform.openai.com/api-keys — apikey `[REDACTED]` — re apply the change again

*Agent action:* added `OPENAI_API_KEY` to the git-ignored `.env`; listed OpenAI models and smoke-tested GPT-4.1 … GPT-6.2.
**Design deviation recorded:** the master prompt locked "Gemini Pro primary + Gemini Flash secondary, no OpenAI".
Because no Gemini Pro model is usable on the free key and the user supplied a paid OpenAI key, the primary
extractor is now an OpenAI GPT vision model and Gemini Flash (free) is the independent secondary — a cross-provider
pair, which also gives more independent errors than two models from the same family.

## Session 1 (continued) — 2026-12-06 (Sunday, PKT)

### Prompt 7
> go ahead with implementation now *(re-issued after the OpenAI key change; the agent then built the full
> pipeline, UI, tests, benchmark and README — see trajectory.md steps 5-17)*

### Prompt 8
> how to run this

*Agent action:* explained setup, app start (uvicorn + Next.js), batch CSV command and other CLI commands.

### Prompt 9
> does this readme contains the detail as requested in the docs @utility-bill-decoder\source\README.md
> also below is copied from the submission site so make sure its ready for submission
> *(pasted the submission-site checklist: ZIP layout output/ source/ demo/; allowed models only — Claude Haiku 4.5,
> gemini-3.5-flash, Gemini 3.5 Flash-Lite, gemini-3.1-flash, Gemini 3.1 Flash-Lite, GPT-4.1 mini, GPT-5 mini;
> Level 1 ≥ 50 %; no hard-coded test answers; optional demo video)*

*Agent action:* found that the code called non-allowed models (gpt-6.2-sol, gpt-5.4, gemini-4-hydrogen,
gemini-2.5-flash). Screened the allowed models on the training bills, switched every role to allowed models,
added an enforced allow-list (`ALLOWED_MODELS`, refused before any request, plus a test), fixed two generic
mapping rules found by the new benchmark ("NOT TO BE PAID" late panel; units equal to a single register on
multi-register bills), regenerated both CSVs and the benchmark, rewrote the README AI-usage section.

### Prompt 10
> is each and everything completed for submission? what else i should do before that ... i am also thinking for
> demo video can you give me instrction for what like what should i demo what should i say with the test
> conversation and what tool should i use

### Prompts 11-18 (2026-12-06)
> just to confirm i will submit via public github link with submission file as well, also add the demo folder in the git
> *(pasted the submission-site sharing rules)*

> run the project

> we are not using the geminai now so remove the gemining, also add a bit small detail in System status like we are using this for that

> give me short and simple notes that i can for recording the demo

> give me some other alternative name suggestion as other may also be using the claude to build this — WattWise AI

> lets go with Tariff Tutor

> whats this folder, it was not earlier, and should this be in git? @utility-bill-decoder\source\cache

> ok push the changes to github
