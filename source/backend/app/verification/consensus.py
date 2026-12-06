"""Field-level consensus across independent candidates (vision models) with OCR + rule evidence.

Agreement between models is NOT proof (they can share errors), so every decision records:
votes, independent OCR support of the printed value, and rule consistency. Printed values are never
modified to force totals to add up.
"""
from __future__ import annotations

import copy
import json
from collections import Counter
from decimal import Decimal

from app.extraction.normalizer import to_level1
from app.extraction.parsing import parse_amount
from app.ocr.parser import OCRIndex
from app.verification.rules import rule_balance, run_rules

# Level 1 field -> raw (canonical) key(s) that carry it
FIELD_SOURCES: dict[str, str] = {
    "provider": "provider", "tariff": "tariff", "sanctioned_load_kw": "sanctioned_load",
    "bill_month": "bill_month", "reading_date": "reading_date", "issue_date": "issue_date", "due_date": "due_date",
    "previous_reading": "meter_registers", "current_reading": "meter_registers", "units_consumed": "units_consumed",
    "line_items": "line_items", "total_charges": "total_charges", "total_taxes": "total_taxes",
    "current_bill": "current_bill", "arrears": "arrears", "payable_within_due_date": "payable_within_due_date",
    "payable_after_due_date": "late_payment",
}
NUMERIC = {"sanctioned_load_kw", "previous_reading", "current_reading", "units_consumed", "total_charges",
           "total_taxes", "current_bill", "arrears", "payable_within_due_date", "payable_after_due_date"}
TEXTUAL = {"tariff"}
_DUP_SUSPECT = {"total_taxes": ("current_bill", "payable_within_due_date", "payable_after_due_date", "total_charges"),
                "total_charges": ("payable_within_due_date", "payable_after_due_date")}
_TOTALS = ("total_charges", "total_taxes", "current_bill", "arrears", "payable_within_due_date",
           "payable_after_due_date")
MARGIN = 0.5


def _norm(v):
    if isinstance(v, Decimal):
        return str(v.normalize())
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return str(Decimal(str(v)).normalize())
    if isinstance(v, list):
        return json.dumps(sorted(json.dumps({k: _norm(x) for k, x in i.items()}, sort_keys=True) for i in v))
    return v


def level1_view(raw: dict) -> dict:
    l1 = to_level1(raw).model_dump()
    l1["line_items"] = {"charges": l1["charges"], "taxes": l1["taxes"]}
    return l1


def _field_value(l1: dict, f: str):
    if f == "line_items":
        return _norm(l1["charges"]) + "|" + _norm(l1["taxes"])
    return _norm(l1.get(f))


def _ocr_support(f: str, l1: dict, ocr: OCRIndex | None) -> float:
    if ocr is None:
        return 0.0
    if f in NUMERIC:
        v = l1.get(f)
        if v is None:
            return 0.0
        s = ocr.supports_number(v)
        return 1.0 if s == "exact" else 0.5 if s == "abs" else 0.0
    if f in TEXTUAL:
        return 1.0 if ocr.supports_text(l1.get(f)) else 0.0
    if f == "line_items":
        amts = [i["amount"] for i in l1["charges"] + l1["taxes"]]
        if not amts:
            return 0.0
        hits = sum(1 for a in amts if ocr.supports_number(a))
        return round(hits / len(amts), 2)
    return 0.0


def _substitute(base_raw: dict, cand_raw: dict, f: str) -> dict:
    r = copy.deepcopy(base_raw)
    r[FIELD_SOURCES[f]] = copy.deepcopy(cand_raw.get(FIELD_SOURCES[f]))
    return r


def decide_fields(cands: list[dict], ocr: OCRIndex | None) -> tuple[dict, list[dict], list[str]]:
    """cands: [{'source': 'openai:gpt-5-mini', 'raw': {...}}, ...] (first = primary).
    Returns (resolved_raw, decisions, unresolved_fields)."""
    base = copy.deepcopy(cands[0]["raw"])
    views = [level1_view(c["raw"]) for c in cands]
    decisions, unresolved = [], []
    for f in FIELD_SOURCES:
        groups: dict[str, list[int]] = {}
        for i, v in enumerate(views):
            groups.setdefault(_field_value(v, f), []).append(i)
        scored = []
        for val, idxs in groups.items():
            i0 = idxs[0]
            sub = _substitute(base, cands[i0]["raw"], f)
            sv = level1_view(sub)
            rb = rule_balance(run_rules(sv, sub))
            ocr_s = _ocr_support(f, views[i0], ocr)
            if f == "line_items" and any(_field_value(views[j[0]], f) == "[]|[]" for j in groups.values()):
                ocr_s = 0.0  # an empty list can never earn OCR credit, so the comparison would be biased
            # OCR only proves a number is printed somewhere: no credit when this reading's value merely
            # duplicates a different total of the same reading (e.g. taxes read as the current bill amount)
            if f in NUMERIC and views[i0].get(f) is not None and any(
                    g != f and views[i0].get(g) == views[i0].get(f) for g in _TOTALS):
                ocr_s = 0.0
            is_null = views[i0].get(f) is None if f != "line_items" else False
            # implausible copy: a subtotal equal to the whole bill / payable of the same reading
            dup = f in _DUP_SUSPECT and views[i0].get(f) is not None and any(
                views[i0].get(g) == views[i0].get(f) for g in _DUP_SUSPECT[f])
            score = (len(idxs) * 1.0 + ocr_s + 0.75 * rb / 3 - (0.25 if is_null and len(groups) > 1 else 0)
                     - (1.5 if dup and len(groups) > 1 else 0))
            scored.append({"value": val, "candidates": [cands[i]["source"] for i in idxs], "votes": len(idxs),
                           "ocr_support": ocr_s, "rule_balance": rb, "score": round(score, 3), "idx": i0})
        scored.sort(key=lambda s: (-s["score"], s["idx"]))
        win = scored[0]
        status = "agreed" if len(scored) == 1 else "resolved"
        # No strict majority among independent readers (e.g. 1 vs 1) -> always ask the next reader / re-check;
        # otherwise the evidence score must win by a clear margin.
        no_majority = win["votes"] * 2 <= len(cands)
        if len(scored) > 1 and (no_majority or win["score"] - scored[1]["score"] < MARGIN):
            status = "disputed"
            unresolved.append(f)
        base[FIELD_SOURCES[f]] = copy.deepcopy(cands[win["idx"]]["raw"].get(FIELD_SOURCES[f]))
        decisions.append({"field": f, "status": status, "chosen_from": win["candidates"],
                          "ocr_support": win["ocr_support"],
                          "alternatives": [{k: s[k] for k in ("value", "candidates", "votes", "ocr_support",
                                                                "rule_balance", "score")} for s in scored]})
    # history: per-month majority vote with OCR tie-break
    base["usage_history"], hist_dec = _merge_history(cands, ocr)
    decisions.append(hist_dec)
    if hist_dec["status"] == "disputed":
        unresolved.append("usage_history")
    base["payment_history"], pay_dec = _merge_payments(cands, ocr)
    decisions.append(pay_dec)
    return base, decisions, unresolved


def _pick_cell(values: list[tuple[str | None, str | None]], ocr: OCRIndex | None) -> tuple[str | None, bool]:
    """values: [(normalised, printed)] from each candidate, primary first. Returns (printed, disputed)."""
    nonnull = [v for v in values if v[0] is not None]
    if not nonnull:
        return values[0][1] if values else None, False
    cnt = Counter(v[0] for v in nonnull)

    def score(k):
        sup = 0.6 if ocr and ocr.supports_number(Decimal(k)) else 0.0
        return cnt[k] + sup

    ranked = sorted(cnt, key=lambda k: -score(k))
    best = ranked[0]
    disputed = len(ranked) > 1 and score(ranked[0]) - score(ranked[1]) < 0.5
    # a value that only some readers saw is kept when it is OCR-confirmed or not contradicted by a majority of nulls
    nulls = len(values) - len(nonnull)
    if nulls > cnt[best] and not (ocr and ocr.supports_number(Decimal(best))):
        return None, True
    return next(v[1] for v in nonnull if v[0] == best), disputed


def _merge_payments(cands: list[dict], ocr: OCRIndex | None) -> tuple[list[dict], dict]:
    by_month: dict[str, list[dict]] = {}
    for c in cands:
        for p in c["raw"].get("payment_history") or []:
            if p.get("month"):
                by_month.setdefault(p["month"], []).append(p)
    merged, disputed = [], []
    for m in sorted(by_month):
        rows = by_month[m]
        out = dict(rows[0])
        for k in ("billed_amount", "payment"):
            vals = [(_norm(parse_amount(r.get(k))), r.get(k)) for r in rows]
            val, dis = _pick_cell(vals, ocr)
            out[k] = val
            if dis:
                disputed.append(f"{m}:{k}")
        merged.append(out)
    return merged, {"field": "payment_history", "status": "disputed" if disputed else "agreed",
                    "disputed_cells": disputed, "months": len(merged)}


def _merge_history(cands: list[dict], ocr: OCRIndex | None) -> tuple[list[dict], dict]:
    per_month: dict[str, list[tuple[str, dict, str]]] = {}
    for c in cands:
        for h in c["raw"].get("usage_history") or []:
            m = h.get("month")
            if m:
                per_month.setdefault(m, []).append((_norm(parse_amount(h.get("units"))), h, c["source"]))
    merged, disputed_months = [], []
    # only readers that actually returned a history table get a vote (an empty answer is not a "no")
    n = sum(1 for c in cands if c["raw"].get("usage_history"))
    for m in sorted(per_month):
        entries = per_month[m]
        if len(entries) * 2 < n and n > 1 and len(entries) == 1 and n >= 3:
            continue  # month seen by a single model out of >=3: likely hallucinated column
        cnt = Counter(e[0] for e in entries)
        ranked = sorted(cnt.items(), key=lambda kv: (
            -(kv[1] + (0.6 if ocr and kv[0] is not None and ocr.supports_number(Decimal(kv[0])) else 0))))
        best = ranked[0][0]
        if len(ranked) > 1 and ranked[0][1] == ranked[1][1]:
            sup = [r for r in ranked if r[0] is not None and ocr and ocr.supports_number(Decimal(r[0]))]
            if len(sup) != 1:
                disputed_months.append(m)
            else:
                best = sup[0][0]
        merged.append(next(e[1] for e in entries if e[0] == best))
    status = "agreed" if not disputed_months else "disputed"
    return merged, {"field": "usage_history", "status": status, "disputed_months": disputed_months,
                    "months": len(merged)}
