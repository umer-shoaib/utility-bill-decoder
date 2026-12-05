"""Field-level scoring of Level 1 predictions against training labels.

Methodology (ours, NOT the official scoring, which is unpublished):
* scalar fields: exact match after normalisation (numbers compared as Decimal, so 1054.00 == 1054;
  null == null counts as correct, per the guide "a correct null is scored as correct").
* charges / taxes: (a) exact list match (types+amounts, order-insensitive, duplicates kept), and
  (b) line-level precision/recall over the multiset of (type, amount).
* hallucination = predicted non-null where label is null; missing = predicted null where label non-null.
"""
from __future__ import annotations

from collections import Counter
from decimal import Decimal

from app.schemas.official import LEVEL1_KEYS

LIST_FIELDS = ("charges", "taxes")
SCALAR_FIELDS = [k for k in LEVEL1_KEYS if k not in LIST_FIELDS]


def _norm(v):
    if isinstance(v, (int, float, Decimal)) and not isinstance(v, bool):
        return Decimal(str(v)).normalize()
    return v


def _items(lst) -> Counter:
    return Counter((i["type"], _norm(i["amount"])) for i in (lst or []))


def score_bill(pred: dict, gold: dict) -> dict:
    out: dict = {"fields": {}, "missing": [], "hallucinated": [], "wrong": []}
    for k in SCALAR_FIELDS:
        p, g = _norm(pred.get(k)), _norm(gold.get(k))
        ok = p == g
        out["fields"][k] = ok
        if not ok:
            if p is None:
                out["missing"].append(k)
            elif g is None:
                out["hallucinated"].append(k)
            else:
                out["wrong"].append(f"{k}: pred={pred.get(k)!r} gold={gold.get(k)!r}")
    for k in LIST_FIELDS:
        pc, gc = _items(pred.get(k)), _items(gold.get(k))
        ok = pc == gc
        out["fields"][k] = ok
        tp = sum((pc & gc).values())
        out[f"{k}_tp"], out[f"{k}_pred"], out[f"{k}_gold"] = tp, sum(pc.values()), sum(gc.values())
        if not ok:
            out["wrong"].append(f"{k}: pred={sorted(pc.elements())} gold={sorted(gc.elements())}")
    out["n_correct"] = sum(out["fields"].values())
    out["n_fields"] = len(out["fields"])
    return out


def score_history(pred_hist: dict[str, Decimal | None], gold_hist: dict[str, int | float]) -> dict:
    tp = sum(1 for m, v in gold_hist.items() if m in pred_hist and _norm(pred_hist[m]) == _norm(v))
    extra = [m for m in pred_hist if m not in gold_hist]
    return {"correct": tp, "gold": len(gold_hist), "extra_months": extra}


def aggregate(results: dict[str, dict]) -> dict:
    n = sum(r["n_fields"] for r in results.values())
    c = sum(r["n_correct"] for r in results.values())
    li_tp = sum(r[f"{k}_tp"] for r in results.values() for k in LIST_FIELDS)
    li_pred = sum(r[f"{k}_pred"] for r in results.values() for k in LIST_FIELDS)
    li_gold = sum(r[f"{k}_gold"] for r in results.values() for k in LIST_FIELDS)
    return {
        "bills": len(results), "field_accuracy": round(c / n, 4) if n else None, "fields_correct": c, "fields_total": n,
        "line_item_precision": round(li_tp / li_pred, 4) if li_pred else None,
        "line_item_recall": round(li_tp / li_gold, 4) if li_gold else None,
        "missing": sum(len(r["missing"]) for r in results.values()),
        "hallucinated": sum(len(r["hallucinated"]) for r in results.values()),
    }
