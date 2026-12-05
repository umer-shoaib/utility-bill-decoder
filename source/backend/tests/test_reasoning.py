import json
from decimal import Decimal as D

from app.extraction.normalizer import to_level1
from app.forecasting.forecast import forecast
from app.reasoning.answer import verify_answer
from app.reasoning.facts import build_facts
from app.reasoning.tools import (QUESTION_TOOLS, months_above, q1_net_metering, q2_highest_month, q3_fpa,
                                 q4_late_surcharge, q5_same_month_last_year, q6_average, q7_summer_winter, q8_payments,
                                 q9_last3, q10_forecast, q11_spread_cost, q12_same_as_last_month, tax_share)
from tests.conftest import raw_ke_standard


def facts(raw=None, cls=None):
    raw = raw or raw_ke_standard()
    l1 = json.loads(to_level1(raw).to_json_line())
    return build_facts("T1", l1, raw, cls or {"net_metering": False, "net_metering_evidence": []})


def test_all_tools_return_nonempty():
    f = facts()
    for q, fn in QUESTION_TOOLS.items():
        r = fn(f)
        assert len(r["draft"]) > 30, q


def test_q1_standard_and_net():
    assert "standard" in q1_net_metering(facts())["draft"]
    nm = q1_net_metering(facts(cls={"net_metering": True, "net_metering_evidence": ["NET METERING CONNECTION"]}))
    assert "net-metered" in nm["draft"] and "NET METERING CONNECTION" in nm["draft"]


def test_q2_excludes_current_month():
    r = q2_highest_month(facts())
    assert r["facts"]["max_units"] == "240" and r["facts"]["max_months"] == ["2025-07"]
    assert "2026-04" not in r["facts"]["window"] and len(r["facts"]["window"]) == 12


def test_q3_fpa_period():
    r = q3_fpa(facts())
    assert "PKR 100.00" in r["draft"] and "February 2026" in r["draft"]


def test_q4_tiers_and_credit():
    r = q4_late_surcharge(facts())
    assert "PKR 155.03" in r["draft"] and "PKR 3,411" in r["draft"]
    raw = raw_ke_standard()
    raw["payable_within_due_date"] = "54770CR"
    raw["late_payment"] = [{"label": "L.P", "deadline": "03/08/26", "surcharge": "0", "payable": "NOT TO BE PAID"}]
    r2 = q4_late_surcharge(facts(raw))
    assert "No late payment surcharge" in r2["draft"] and "credit" in r2["draft"]


def test_q5_same_month_last_year():
    r = q5_same_month_last_year(facts())
    assert r["facts"]["last_year_units"] == "140" and r["facts"]["difference"] == "10"


def test_q5_missing_month():
    raw = raw_ke_standard()
    raw["usage_history"] = raw["usage_history"][1:]
    r = q5_same_month_last_year(facts(raw))
    assert r["missing"] and "not possible" in r["draft"]


def test_q6_average():
    r = q6_average(facts())
    vals = [140, 138, 200, 240, 203, 176, 173, 187, 124, 96, 88, 115]
    assert D(r["facts"]["average"]) == (D(sum(vals)) / 12).quantize(D("0.01"))
    assert r["facts"]["n"] == 12


def test_q7_summer_winter_complete():
    r = q7_summer_winter(facts())
    assert r["facts"]["summer_total"] == str(200 + 240 + 203)
    assert r["facts"]["winter_total"] == str(124 + 96 + 88)


def test_q8_payments_limited_rows():
    r = q8_payments(facts())
    assert "only 3 payment record" in r["draft"]


def test_q8_unpaid_detection():
    raw = raw_ke_standard()
    raw["payment_history"][0]["payment"] = None
    r = q8_payments(facts(raw))
    assert r["facts"]["unpaid"] == ["2026-03"]


def test_q9_trend():
    r = q9_last3(facts())
    assert r["facts"]["units"] == ["88", "115", "150"] and "UP" in r["draft"]


def test_q10_forecast_labelled():
    r = q10_forecast(facts())
    assert r["draft"].startswith("Estimate") and r["facts"]["point"] is not None


def test_forecast_methods_deterministic():
    s = {f"2025-{m:02d}": D(v) for m, v in zip(range(1, 13), [100] * 12)}
    s["2026-01"] = D(130)
    fc = forecast(s, "2026-02")
    assert fc["methods"]["seasonal naive (same month last year)"] == D(100)
    assert fc["methods"]["3-month moving average"] == D(110)
    assert fc["methods"]["weighted average (0.2/0.3/0.5)"] == D(115)


def test_q11_partial_history_estimate():
    r = q11_spread_cost(facts())
    assert r["draft"].startswith("Estimate") and "only 3" in r["draft"]


def test_q12_estimate():
    r = q12_same_as_last_month(facts())
    assert r["draft"].startswith("Estimate") and r["facts"]["last_month_units"] == "115"


def test_negative_net_units_note():
    raw = raw_ke_standard()
    for h in raw["usage_history"][:3]:
        h["units"] = "-" + h["units"]
    r = q6_average(facts(raw, {"net_metering": True, "net_metering_evidence": ["x"]}))
    assert "NET units" in r["draft"]


def test_helpers():
    assert "16." in tax_share(facts())["draft"]
    assert months_above(facts(), D(200))["facts"]["count"] == 2


def test_verify_answer_blocks_new_numbers():
    res = q6_average(facts())
    assert verify_answer(res["draft"], res, "q") == []
    assert verify_answer("Your average is 999 units which is high and important to know.", res, "q")
    est = q10_forecast(facts())
    assert "estimate label dropped" in verify_answer("You will use about some units next month, roughly as usual.", est, "q")
