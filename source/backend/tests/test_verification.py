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
    assert d["status"] == "resolved" and d["chosen_from"] == ["p"]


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
