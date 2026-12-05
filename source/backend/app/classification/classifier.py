"""Provider / layout / connection-type classification from printed text evidence.

Sources: local OCR text (independent of the LLMs) plus each vision model's reported provider/layout.
Net metering is inferred only from explicit printed evidence (labels, import/export registers,
customer type NM, net-metering benefit) — never from a zero payable alone.
"""
from __future__ import annotations

import re
from collections import Counter
from functools import lru_cache

import yaml

from app.config import get_settings
from app.ocr.parser import OCRIndex

PROVIDER_PATTERNS = {
    "KE": [r"k-?electric", r"ke ntn", r"ke gst", r"bill calculation", r"13 month usage history", r"\bkesc\b"],
    "LESCO": [r"lahore electric", r"\blesco\b"],
    "IESCO": [r"islamabad electric", r"\biesco\b", r"\biesc\b"],
}
NET_METERING = [r"net\s*metering", r"import energy", r"export energy", r"\bexport\b", r"net metering benefit",
                r"prosumer"]


@lru_cache
def load_profiles() -> dict:
    p = get_settings().configs_dir / "profiles" / "profiles.yaml"
    return yaml.safe_load(p.read_text(encoding="utf-8"))["profiles"]


def classify(ocr: OCRIndex | None, raws: list[dict]) -> dict:
    text = ocr.text_lower if ocr else ""
    ocr_votes = {p: sum(bool(re.search(rx, text)) for rx in pats) for p, pats in PROVIDER_PATTERNS.items()}
    model_votes = Counter(r.get("provider") for r in raws if r.get("provider"))
    score = {p: ocr_votes.get(p, 0) * 1.0 + model_votes.get(p, 0) * 1.5 for p in PROVIDER_PATTERNS}
    provider = max(score, key=score.get) if any(score.values()) else None

    evidence = []
    for r in raws:
        evidence += [e for e in (r.get("net_metering_evidence") or []) if e]
        if (r.get("customer_type") or "").strip().upper() == "NM":
            evidence.append("Customer Type: NM")
    ocr_nm = [rx for rx in NET_METERING if re.search(rx, text)]
    net_metering = bool(evidence) and (bool(ocr_nm) or len(raws) > 1 or not ocr)
    regs = max((len(r.get("meter_registers") or []) for r in raws), default=0)
    labels = " ".join((g.get("label") or "") for r in raws for g in (r.get("meter_registers") or [])).lower()
    tou = "peak" in labels or "peak" in text and regs > 1
    category = " ".join(filter(None, [raws[0].get("tariff_category") if raws else None,
                                      raws[0].get("tariff") if raws else None])).lower()
    layout_votes = Counter(r.get("layout") for r in raws if r.get("layout"))
    layout = layout_votes.most_common(1)[0][0] if layout_votes else "other"
    if provider == "KE":
        profile = "ke_net_metering" if net_metering else ("ke_time_of_use" if tou else "ke_standard")
    elif provider == "LESCO":
        profile = "lesco_legacy" if layout == "lesco_legacy" else "lesco_modern"
    elif provider == "IESCO":
        profile = "iesco_modern"
    else:
        profile = "generic"
    return {
        "provider": provider, "provider_scores": score, "ocr_provider_hits": ocr_votes,
        "layout": layout, "profile": profile,
        "net_metering": net_metering, "net_metering_evidence": sorted(set(evidence))[:8], "ocr_net_metering_hits": ocr_nm,
        "time_of_use": bool(tou), "register_count": regs,
        "protected": "protected" in text and "unprotected" not in text,
        "commercial": "commercial" in category or bool(re.search(r"\ba-?2", category)),
    }
