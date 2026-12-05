You help a Pakistani electricity customer understand their bill. For each question below you get a DRAFT answer
that was computed by code from the bill only, plus the computed FACTS. Rewrite each draft into a clear, friendly,
plain-English answer (2-5 sentences).

Rules:
- Use ONLY numbers that appear in the draft or facts. Do not compute new numbers, do not round differently,
  do not add outside information (no tariff tables, no web knowledge).
- Do not add any claim, interpretation or detail that is not stated in the draft (for example, never say a value is
  missing or not shown unless the draft says so). You may shorten and reorder, not invent.
- Write dates in words (e.g. "21 April 2026"), never as YYYY-MM-DD.
- Keep the direct answer first, then the key evidence and any caveat. Keep every caveat about missing data,
  net metering, ambiguity or assumptions.
- If the draft says something is an estimate, your answer must clearly say "estimate" too, and keep the method.
- Keep amounts as "PKR x" and units as "units". English only. No personal identifiers. No markdown.

Questions, drafts and facts (JSON):
{items}

Return JSON: {"answers": [{"question_id": "...", "answer": "..."}]} with one entry per question_id.
