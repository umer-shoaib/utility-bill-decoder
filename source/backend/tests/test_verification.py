import copy
import json

from app.ocr.paddle import OCRToken
from app.ocr.parser import OCRIndex
from app.verification.consensus import decide_fields, level1_view
from app.verification.rules import run_rules
from app.workflows.extraction_graph import route_after_consensus
from tests.conftest import raw_ke_standard


def _rules(raw):
    return {r["rule"]: r["status"] for r in run_rules(level1_view(raw), raw)}


def test_rules_pass_on_consistent_bill():
    r = _rules(raw_ke_standard())
    assert r["reading_difference"] == "pass"
    assert r["charges_sum"] == "pass"
    assert r["taxes_sum"] == "pass"
    assert r["current_bill_composition"] == "pass"
    assert r["payable_composition"] == "pass"
    assert r["date_order"] == "pass"


def test_rules_flag_inconsistency():
    raw = raw_ke_standard()
    raw["total_taxes"] = "900.00"
    raw["reading_date"] = "30-Apr-26"
    r = _rules(raw)
    assert r["taxes_sum"] == "fail" and r["date_order"] == "fail"


def test_consensus_agreement():
    a, b = raw_ke_standard(), raw_ke_standard()
    resolved, dec, unresolved = decide_fields([{"source": "p", "raw": a}, {"source": "s", "raw": b}], None)
    assert unresolved == []
    assert all(d["status"] == "agreed" for d in dec)


def test_consensus_uses_ocr_and_rules_to_break_disagreement():
    a, b = raw_ke_standard(), raw_ke_standard()
    b["total_taxes"] = "560.00"  # secondary misread; OCR shows 500.00, taxes sum to 500
    ocr = OCRIndex.build([OCRToken("Taxes and Duties", 0.99, (0, 0, 10, 10)), OCRToken("500.00", 0.99, (20, 0, 30, 10))])
    resolved, dec, unresolved = decide_fields([{"source": "s", "raw": b}, {"source": "p", "raw": a}], ocr)
    assert resolved["total_taxes"] == "500.00"
    d = next(x for x in dec if x["field"] == "total_taxes")
    assert d["chosen_from"] == ["p"]
    assert d["status"] == "disputed" and "total_taxes" in unresolved  # 1 vs 1: third reader is consulted


def test_majority_of_three_resolves_and_duplicate_total_gets_no_ocr_credit():
    a, b, c = raw_ke_standard(), raw_ke_standard(), raw_ke_standard()
    b["total_taxes"] = b["current_bill"]  # misread: taxes copied from the current bill amount
    ocr = OCRIndex.build([OCRToken("3,100.50", 0.99, (0, 0, 10, 10))])
    resolved, dec, unresolved = decide_fields([{"source": "s", "raw": b}, {"source": "p", "raw": a},
                                               {"source": "t", "raw": c}], ocr)
    d = next(x for x in dec if x["field"] == "total_taxes")
    assert resolved["total_taxes"] == "500.00" and "total_taxes" not in unresolved
    bad = next(x for x in d["alternatives"] if x["candidates"] == ["s"])
    assert bad["ocr_support"] == 0.0


def test_consensus_never_rewrites_printed_value_to_force_totals():
    a = raw_ke_standard()
    a["total_taxes"] = "777.00"  # both agree on a value that breaks the sum: keep it, flag via rules
    resolved, dec, _ = decide_fields([{"source": "p", "raw": a}, {"source": "s", "raw": copy.deepcopy(a)}], None)
    assert resolved["total_taxes"] == "777.00"


def test_history_merge_majority():
    a, b, c = raw_ke_standard(), raw_ke_standard(), raw_ke_standard()
    b["usage_history"][3]["units"] = "999"
    merged, dec, _ = decide_fields([{"source": "p", "raw": a}, {"source": "s", "raw": b}, {"source": "t", "raw": c}], None)
    assert merged["usage_history"][3]["units"] == a["usage_history"][3]["units"]


def test_router_bounded(isolated_settings):
    s = isolated_settings
    st = {"unresolved": ["tariff"], "round": 0}
    assert route_after_consensus(st) == "tiebreak"
    st.update({"tiebreak_done": True, "round": 1})
    assert route_after_consensus(st) == "verify"
    st.update({"verify_done": True, "round": 2})
    assert route_after_consensus(st) == "finalize"
    assert route_after_consensus({"unresolved": [], "round": 0}) == "finalize"
    s.max_verification_rounds = 0
    assert route_after_consensus({"unresolved": ["tariff"], "round": 0}) == "finalize"
    json.dumps(st)


def test_shared_copy_error_loses_to_arithmetic_consistent_reading():
    good = raw_ke_standard()
    bad1, bad2 = raw_ke_standard(), raw_ke_standard()
    for b in (bad1, bad2):
        b["total_taxes"] = b["current_bill"]  # two readers copy the current bill into taxes
    resolved, dec, _ = decide_fields([{"source": "g", "raw": good}, {"source": "b1", "raw": bad1},
                                      {"source": "b2", "raw": bad2}], None)
    assert resolved["total_taxes"] == "500.00"


def test_verifier_cannot_override_with_rule_breaking_value():
    from app.verification.resolver import apply_verification
    good = raw_ke_standard()
    bad = raw_ke_standard()
    bad["total_taxes"] = bad["current_bill"]
    resolved, dec, _ = decide_fields([{"source": "g", "raw": good}, {"source": "b", "raw": bad}], None)
    from decimal import Decimal
    still = apply_verification(resolved, dec, {"total_taxes": {"value": Decimal("3100.50"), "printed": "3,100.50",
                                                              "confidence": "high", "evidence": "Taxes"}}, None)
    assert resolved["total_taxes"] == "500.00" and "total_taxes" in still
