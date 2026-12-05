"""Answer generation: deterministic tool facts -> LLM verbalisation -> numeric verification.

The LLM may only rephrase. Every number in its answer must appear in the tool's facts/draft
(formatting-insensitive); otherwise the verified deterministic draft is used. Estimates must stay
labelled. Failures (quota, timeouts) fall back to the draft so no answer is ever blank.
"""
from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation

from app.config import get_settings
from app.llm.client import LLMError, generate
from app.reasoning.facts import BillFacts
from app.reasoning.tools import QUESTION_TOOLS
from app.tracing.logger import trace

PROMPT_VERSION = "answer_polish_v1"
_NUM = re.compile(r"(?<![A-Za-z])[-+]?\d[\d,]*(?:\.\d+)?")

SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["answers"],
    "properties": {"answers": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["question_id", "answer"],
        "properties": {"question_id": {"type": "string"}, "answer": {"type": "string"}}}}},
}


def _nums(text: str) -> set[Decimal]:
    out = set()
    for m in _NUM.findall(text or ""):
        try:
            d = Decimal(m.replace(",", "").replace("+", ""))
        except InvalidOperation:
            continue
        out.add(abs(d).normalize())
    return out


def allowed_numbers(res: dict, question: str) -> set[Decimal]:
    blob = res["draft"] + " " + json.dumps(res["facts"], default=str) + " " + question
    allowed = _nums(blob)
    allowed |= {Decimal(i) for i in range(0, 13)}  # small counts / ordinals
    return allowed


def verify_answer(answer: str, res: dict, question: str) -> list[str]:
    problems = []
    if len((answer or "").strip()) < 30:
        problems.append("too short")
    extra = sorted(str(n) for n in _nums(answer) - allowed_numbers(res, question))
    if extra:
        problems.append(f"numbers not in facts: {extra[:6]}")
    if "estimate" in res["draft"].lower() and "estimat" not in (answer or "").lower():
        problems.append("estimate label dropped")
    return problems


def run_tools(facts: BillFacts, qids: list[str]) -> dict[str, dict]:
    out = {}
    for q in qids:
        try:
            out[q] = QUESTION_TOOLS[q](facts)
        except Exception as e:  # noqa: BLE001 - a tool bug must not blank the answer
            trace("tool_error", bill_id=facts.bill_id, question_id=q, error=repr(e))
            out[q] = {"draft": "I could not compute this answer reliably from the extracted bill data.",
                      "facts": {"error": repr(e)}, "assumptions": [], "missing": ["tool error"]}
    return out


def answer_questions(facts: BillFacts, questions: list[tuple[str, str]], polish: bool = True,
                     run_id: str = "", fresh: bool = False) -> dict[str, dict]:
    """questions: [(question_id, question_text)] for the official Q1..Q12.
    Returns {qid: {answer, method, facts, draft, problems}}."""
    s = get_settings()
    tool_res = run_tools(facts, [q for q, _ in questions])
    results = {q: {"answer": tool_res[q]["draft"], "method": "deterministic", "facts": tool_res[q]["facts"],
                   "draft": tool_res[q]["draft"], "assumptions": tool_res[q]["assumptions"],
                   "missing": tool_res[q]["missing"], "problems": []} for q, _ in questions}
    if not polish:
        return results
    items = [{"question_id": q, "question": text, "draft": tool_res[q]["draft"], "facts": tool_res[q]["facts"]}
             for q, text in questions]
    prompt = (s.prompts_dir / "reasoning" / f"{PROMPT_VERSION}.md").read_text(encoding="utf-8")
    prompt = prompt.replace("{items}", json.dumps(items, ensure_ascii=False, default=str))
    try:
        r = generate(provider=s.reasoning_provider, model=s.reasoning_model, prompt=prompt, schema=SCHEMA,
                     schema_name="answers", purpose="reason:polish", run_id=run_id, fresh=fresh, reasoning="low")
    except LLMError as e:
        trace("polish_failed", bill_id=facts.bill_id, error=str(e))
        return results
    texts = dict((questions[i][0], questions[i][1]) for i in range(len(questions)))
    for a in (r.data or {}).get("answers", []):
        q = a.get("question_id")
        if q not in results:
            continue
        probs = verify_answer(a.get("answer", ""), tool_res[q], texts[q])
        if probs:
            results[q]["problems"] = probs
            trace("polish_rejected", bill_id=facts.bill_id, question_id=q, problems=probs)
        else:
            results[q]["answer"] = a["answer"].strip()
            results[q]["method"] = f"tool+{r.model}"
    return results
