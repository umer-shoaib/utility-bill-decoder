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
