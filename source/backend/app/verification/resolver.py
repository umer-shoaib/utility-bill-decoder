"""Targeted crop re-extraction for disputed scalar fields.

Crop regions are located from OCR label anchors (never invented coordinates); if no anchor is found
the verifier sees only the full image. The verifier's printed reading is parsed by the same
deterministic parsers and accepted only when it matches a candidate or is independently supported
by OCR, or when the verifier reports high confidence. Otherwise the field stays flagged uncertain.
"""
from __future__ import annotations

import copy
from decimal import Decimal

from PIL import Image

from app.config import get_settings
from app.extraction.parsing import parse_amount, parse_date, parse_month
from app.llm.client import ImageInput, generate
from app.ocr.parser import OCRIndex
from app.preprocessing.cropping import Box, crop

PROMPT_VERSION = "targeted_v1"

ANCHORS: dict[str, list[str]] = {
    "sanctioned_load_kw": [r"sanc\.?\s*load", r"san\s*load", r"s\.\s*load"],
    "tariff": [r"^tariff$", r"tariff"],
    "bill_month": [r"bill\s*month"],
    "reading_date": [r"reading\s*date"],
    "issue_date": [r"issue\s*date"],
    "due_date": [r"due\s*date"],
    "units_consumed": [r"units", r"current month"],
    "total_charges": [r"total electricity charges", r"^electricity charges$", r"bill calculation"],
    "total_taxes": [r"taxes and duties", r"^taxes", r"government charges"],
    "current_bill": [r"current bill", r"current month"],
    "arrears": [r"arrears", r"previous dues"],
    "payable_within_due_date": [r"payable within", r"amount payable within", r"amount due"],
    "payable_after_due_date": [r"payable after", r"after due", r"with 10% lps", r"lps"],
}
RAW_KEY = {"sanctioned_load_kw": "sanctioned_load", "payable_after_due_date": "late_payment"}

SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["fields"],
    "properties": {"fields": {"type": "array", "items": {
        "type": "object", "additionalProperties": False,
        "required": ["field", "printed_value", "confidence", "evidence"],
        "properties": {
            "field": {"type": "string"},
            "printed_value": {"type": ["string", "null"]},
            "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
            "evidence": {"type": "string", "description": "the printed label next to the value"},
        }}}},
}


def _parse(field: str, text: str | None):
    if field in ("bill_month",):
        return parse_month(text)
    if field.endswith("_date"):
        return parse_date(text)
    if field == "tariff":
        return (text or "").strip() or None
    if field == "payable_after_due_date":
        vals = [parse_amount(p) for p in (text or "").split(";")]
        vals = [v for v in vals if v is not None]
        return max(vals) if vals else None
    return parse_amount(text)


def _crop_for(field: str, im: Image.Image, ocr: OCRIndex | None):
    if ocr is None:
        return None
    tok = ocr.find_anchor(ANCHORS.get(field, []))
    if tok is None:
        return None
    W, H = im.size
    x0, y0, x1, y1 = tok.box
    box = Box(max(0, x0 - 0.08 * W), max(0, y0 - 0.05 * H), min(W, x1 + 0.45 * W), min(H, y1 + 0.12 * H))
    return crop(im, box, pad=0.02)


def verify_fields(fields: list[str], decisions: list[dict], image: ImageInput, im: Image.Image,
                  ocr: OCRIndex | None, run_id: str = "", fresh: bool = False) -> dict[str, dict]:
    """Return {field: {'value': parsed, 'printed': str, 'confidence': ..., 'crop_box': [...]}}."""
    s = get_settings()
    dec_by = {d["field"]: d for d in decisions}
    lines, crops, boxes = [], [], {}
    for f in fields:
        alts = dec_by.get(f, {}).get("alternatives", [])
        cand_txt = "; ".join(f"{a['value']!r} (from {', '.join(a['candidates'])})" for a in alts)
        lines.append(f"- {f}: candidates {cand_txt}")
        c = _crop_for(f, im, ocr)
        if c is not None and len(crops) < 4:
            crops.append(ImageInput(c.png_bytes(), "image/png", f"{image.sha256}:{f}:{c.box.as_int()}", f"crop:{f}"))
            boxes[f] = list(c.box.as_int())
    prompt = (s.prompts_dir / "verification" / f"{PROMPT_VERSION}.md").read_text(encoding="utf-8")
    prompt = prompt.replace("{fields}", "\n".join(lines))
    r = generate(provider=s.verifier_provider, model=s.verifier_model, prompt=prompt, images=[image] + crops,
                 schema=SCHEMA, schema_name="field_verification", purpose="verify:targeted", run_id=run_id,
                 fresh=fresh)
    out = {}
    for item in (r.data or {}).get("fields", []):
        f = item.get("field")
        if f in fields:
            out[f] = {"value": _parse(f, item.get("printed_value")), "printed": item.get("printed_value"),
                      "confidence": item.get("confidence"), "evidence": item.get("evidence"),
                      "crop_box": boxes.get(f), "model": r.model}
    return out


def apply_verification(resolved_raw: dict, decisions: list[dict], verified: dict[str, dict],
                       ocr: OCRIndex | None) -> list[str]:
    """Accept verifier readings that match a candidate / OCR / high confidence. Returns still-unresolved."""
    from app.verification.consensus import level1_view  # local import to avoid cycle

    still = []
    dec_by = {d["field"]: d for d in decisions}
    for f, v in verified.items():
        d = dec_by.get(f)
        if d is None:
            continue
        val = v["value"]
        key = str(val.normalize()) if isinstance(val, Decimal) else val
        cand_vals = [a["value"] for a in d["alternatives"]]
        ocr_ok = bool(ocr and isinstance(val, Decimal) and ocr.supports_number(val))
        accept = key in cand_vals or ocr_ok or v["confidence"] == "high"
        d["verification"] = {**v, "value": str(val) if val is not None else None, "accepted": accept,
                             "matches_candidate": key in cand_vals, "ocr_support": ocr_ok}
        if not accept:
            still.append(f)
            continue
        current = level1_view(resolved_raw).get(f)
        cur_key = str(current.normalize()) if isinstance(current, Decimal) else current
        if cur_key != key:
            # never accept a re-read that makes the bill's own arithmetic less consistent than the
            # consensus value it would replace (the verifier can repeat a reader's mistake)
            from app.verification.rules import rule_balance, run_rules
            trial = copy.deepcopy(resolved_raw)
            _override(trial, f, v["printed"])
            before = rule_balance(run_rules(level1_view(resolved_raw), resolved_raw))
            after = rule_balance(run_rules(level1_view(trial), trial))
            if after < before:
                d["verification"].update(accepted=False, rejected_reason=f"rule balance {before} -> {after}")
                still.append(f)
                continue
            _override(resolved_raw, f, v["printed"])
        d["status"] = "verified"
    return still


def _override(raw: dict, f: str, printed: str | None):
    if f == "payable_after_due_date":
        raw["late_payment"] = [{"label": "verified late payable", "deadline": None, "surcharge": None,
                                "payable": p.strip()} for p in (printed or "").split(";") if p.strip()]
    elif f in ("previous_reading", "current_reading"):
        return  # register structure is taken whole from the winning candidate
    else:
        raw[RAW_KEY.get(f, f)] = printed
    raw.setdefault("_overrides", []).append(f)
