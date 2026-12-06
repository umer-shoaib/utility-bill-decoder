"""LangGraph extraction + verification workflow.

START -> preprocess -> (extract_primary || extract_secondary || ocr) -> consensus
      -> [tiebreak -> consensus] -> [verify] -> finalize -> END

Parallel branches write disjoint state keys (candidates use an additive reducer) so there are no
reducer races. Rounds are bounded by MAX_VERIFICATION_ROUNDS; quota/partial failures degrade
gracefully (recorded in `errors`), and the run fails only if no extractor succeeded.
"""
from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.classification.classifier import classify
from app.config import get_settings
from app.extraction.full_image import PROMPT_VERSION, extract_full_image
from app.extraction.parsing import parse_amount
from app.llm.client import ImageInput, LLMError
from app.ocr.parser import OCRIndex
from app.preprocessing.enhancement import PREPROCESS_VERSION, build_variants
from app.preprocessing.quality import LoadedImage
from app.tracing.logger import Timer, trace
from app.verification.consensus import decide_fields, level1_view
from app.verification.resolver import apply_verification, verify_fields
from app.verification.rules import history_issues, run_rules

SCALAR_VERIFIABLE = {"sanctioned_load_kw", "tariff", "bill_month", "reading_date", "issue_date", "due_date",
                     "units_consumed", "total_charges", "total_taxes", "current_bill", "arrears",
                     "payable_within_due_date", "payable_after_due_date"}


class ExtractionState(TypedDict, total=False):
    run_id: str
    fresh: bool
    image: LoadedImage
    variants: dict[str, Any]
    candidates: Annotated[list[dict], operator.add]
    ocr_tokens: list
    errors: Annotated[list[dict], operator.add]
    stages: Annotated[list[dict], operator.add]
    classification: dict
    resolved_raw: dict
    decisions: list[dict]
    unresolved: list[str]
    round: int
    tiebreak_done: bool
    verify_done: bool
    level1: dict
    rules: list[dict]


def _png(im, sha: str, label: str, mime="image/png") -> ImageInput:
    import io
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return ImageInput(buf.getvalue(), mime, f"{sha}:{label}:{PREPROCESS_VERSION}", label)


def _stage(name: str, **kw) -> dict:
    return {"stage": name, **kw}


def preprocess(state: ExtractionState) -> dict:
    li = state["image"]
    with Timer() as t:
        variants = build_variants(li)
    trace("node", run_id=state["run_id"], node="preprocess", metrics=li.metrics, variants=list(variants), ms=t.ms)
    return {"variants": variants, "round": 0, "stages": [_stage("preprocess", ms=t.ms, metrics=li.metrics,
                                                                   variants=list(variants))]}


def _extract(state: ExtractionState, role: str, provider: str, model: str, variant: str = "original",
             fallback: str = "") -> dict:
    out = _extract_once(state, role, provider, model, variant)
    if "errors" in out and fallback and out["errors"][0].get("permanent"):
        fp, _, fm = fallback.partition(":")
        if fp and fm and f"{fp}:{fm}" != f"{provider}:{model}":
            trace("fallback", run_id=state["run_id"], role=role, failed=f"{provider}:{model}", fallback=fallback)
            out2 = _extract_once(state, role, fp, fm, variant)
            out2.setdefault("errors", [])
            out2["errors"] = out["errors"] + [{"stage": f"extract_{role}", "error": f"degraded: used fallback {fallback}",
                                               "permanent": False}] + out2["errors"]
            return out2
    return out


def _extract_once(state: ExtractionState, role: str, provider: str, model: str, variant: str = "original") -> dict:
    li: LoadedImage = state["image"]
    im = state["variants"].get(variant, li.pil)
    img = _png(im, li.sha256, variant)
    try:
        with Timer() as t:
            r = extract_full_image(img, provider, model, run_id=state["run_id"], fresh=state.get("fresh", False))
        return {"candidates": [{"source": f"{provider}:{model}", "role": role, "variant": variant, "raw": r.data,
                                "cached": r.cached, "ms": r.duration_ms}],
                "stages": [_stage(f"extract_{role}", model=f"{provider}:{model}", ms=t.ms, cached=r.cached)]}
    except LLMError as e:
        trace("node_error", run_id=state["run_id"], node=f"extract_{role}", error=str(e))
        return {"errors": [{"stage": f"extract_{role}", "model": f"{provider}:{model}", "error": str(e),
                            "permanent": e.permanent}]}


def extract_primary(state: ExtractionState) -> dict:
    s = get_settings()
    return _extract(state, "primary", s.primary_provider, s.primary_model, fallback=s.primary_fallback)


def extract_secondary(state: ExtractionState) -> dict:
    s = get_settings()
    if not s.enable_secondary:
        return {"stages": [_stage("extract_secondary", skipped=True)]}
    return _extract(state, "secondary", s.secondary_provider, s.secondary_model, fallback=s.secondary_fallback)


def ocr_node(state: ExtractionState) -> dict:
    s = get_settings()
    if not s.enable_ocr:
        return {"ocr_tokens": [], "stages": [_stage("ocr", skipped=True)]}
    li: LoadedImage = state["image"]
    try:
        from app.ocr.paddle import run_ocr
        with Timer() as t:
            toks = run_ocr(li.pil, li.sha256, "original", fresh=state.get("fresh", False), run_id=state["run_id"])
        return {"ocr_tokens": toks, "stages": [_stage("ocr", tokens=len(toks), ms=t.ms)]}
    except Exception as e:  # noqa: BLE001 - OCR failure must not stop the vision pipeline
        trace("node_error", run_id=state["run_id"], node="ocr", error=str(e)[:500])
        return {"ocr_tokens": [], "errors": [{"stage": "ocr", "error": f"OCR unavailable (degraded mode): {e}"[:300],
                                              "permanent": False}]}


def _ocr_index(state) -> OCRIndex | None:
    toks = state.get("ocr_tokens") or []
    return OCRIndex.build(toks) if toks else None


def consensus(state: ExtractionState) -> dict:
    cands = state.get("candidates") or []
    if not cands:
        raise RuntimeError("All extractors failed: " + "; ".join(e["error"] for e in state.get("errors", [])))
    order = {"primary": 0, "secondary": 1, "tiebreak": 2}
    cands = sorted(cands, key=lambda c: order.get(c["role"], 9))
    ocr = _ocr_index(state)
    resolved, decisions, unresolved = decide_fields(cands, ocr)
    cls = classify(ocr, [c["raw"] for c in cands])
    trace("node", run_id=state["run_id"], node="consensus", candidates=[c["source"] for c in cands],
          unresolved=unresolved, decisions=decisions, classification=cls)
    return {"resolved_raw": resolved, "decisions": decisions, "unresolved": unresolved, "classification": cls,
            "stages": [_stage("consensus", candidates=len(cands), unresolved=list(unresolved))]}


def route_after_consensus(state: ExtractionState) -> str:
    s = get_settings()
    unresolved = state.get("unresolved") or []
    if not unresolved or state.get("round", 0) >= s.max_verification_rounds:
        return "finalize"
    if not state.get("tiebreak_done") and s.tiebreak_model:
        return "tiebreak"
    if not state.get("verify_done") and any(f in SCALAR_VERIFIABLE for f in unresolved):
        return "verify"
    return "finalize"


def tiebreak(state: ExtractionState) -> dict:
    s = get_settings()
    if "enhanced" not in state["variants"]:  # always give the third reader a different input than the first
        from app.preprocessing.enhancement import clahe, sharpen, upscale
        base = state["variants"].get("deskewed", state["image"].pil)
        state["variants"]["enhanced"] = sharpen(clahe(upscale(base)))
    variant = "enhanced"
    out = _extract(state, "tiebreak", s.tiebreak_provider, s.tiebreak_model, variant, fallback=s.tiebreak_fallback)
    out.update({"tiebreak_done": True, "round": state.get("round", 0) + 1})
    return out


def verify(state: ExtractionState) -> dict:
    li: LoadedImage = state["image"]
    fields = [f for f in state["unresolved"] if f in SCALAR_VERIFIABLE]
    ocr = _ocr_index(state)
    decisions = state["decisions"]
    resolved = dict(state["resolved_raw"])
    errors = []
    still = list(state["unresolved"])
    try:
        verified = verify_fields(fields, decisions, _png(li.pil, li.sha256, "original"), li.pil, ocr,
                                 run_id=state["run_id"], fresh=state.get("fresh", False))
        rem = apply_verification(resolved, decisions, verified, ocr)
        still = [f for f in state["unresolved"] if f not in fields] + rem
    except LLMError as e:
        errors.append({"stage": "verify", "error": str(e), "permanent": e.permanent})
    return {"resolved_raw": resolved, "decisions": decisions, "unresolved": still, "verify_done": True,
            "round": state.get("round", 0) + 1, "errors": errors,
            "stages": [_stage("verify", fields=fields, remaining=still)]}


def finalize(state: ExtractionState) -> dict:
    raw = state["resolved_raw"]
    from app.extraction.normalizer import to_level1
    l1 = to_level1(raw)
    l1_obj = l1.model_dump(mode="json")
    rules = run_rules(level1_view(raw), raw) + history_issues(raw.get("usage_history") or [])
    for d in state.get("decisions", []):
        if d["field"] in (state.get("unresolved") or []) and d["status"] != "verified":
            d["status"] = "uncertain"
    trace("node", run_id=state["run_id"], node="finalize", level1=l1.to_json_line(), rules=rules,
          unresolved=state.get("unresolved"))
    return {"level1": json_loads(l1.to_json_line()), "rules": rules,
            "stages": [_stage("finalize", failed_rules=[r["rule"] for r in rules if r["status"] == "fail"])]}


def json_loads(s: str):
    import json
    return json.loads(s)


def build_graph():
    g = StateGraph(ExtractionState)
    g.add_node("preprocess", preprocess)
    g.add_node("extract_primary", extract_primary)
    g.add_node("extract_secondary", extract_secondary)
    g.add_node("ocr", ocr_node)
    g.add_node("consensus", consensus)
    g.add_node("tiebreak", tiebreak)
    g.add_node("verify", verify)
    g.add_node("finalize", finalize)
    g.add_edge(START, "preprocess")
    for n in ("extract_primary", "extract_secondary", "ocr"):
        g.add_edge("preprocess", n)
    g.add_edge(["extract_primary", "extract_secondary", "ocr"], "consensus")
    g.add_conditional_edges("consensus", route_after_consensus,
                            {"tiebreak": "tiebreak", "verify": "verify", "finalize": "finalize"})
    g.add_edge("tiebreak", "consensus")
    g.add_edge("verify", "finalize")
    g.add_edge("finalize", END)
    return g.compile()


_GRAPH = None


def get_graph():
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = build_graph()
    return _GRAPH


__all__ = ["get_graph", "PROMPT_VERSION", "parse_amount"]
