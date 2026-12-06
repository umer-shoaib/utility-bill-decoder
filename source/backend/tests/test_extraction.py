import copy
import json
from decimal import Decimal as D

import pytest

from app.extraction.normalizer import classify_charge, classify_tax, to_level1
from app.extraction.parsing import has_secondary_number, parse_amount, parse_date, parse_month
from app.schemas.official import LEVEL1_KEYS, Level1, dumps_decimal
from tests.conftest import raw_ke_standard


@pytest.mark.parametrize("text,expected", [
    ("Rs. 19,964", D("19964")), ("38209CR", D("-38209")), ("54770 CR", D("-54770")), ("Rs. -0.53", D("-0.53")),
    ("1,054.00", D("1054.00")), ("-1,442.74", D("-1442.74")), ("(1,200)", D("-1200")), ("0", D("0")),
    ("NOT TO BE PAID", None), ("", None), (None, None), ("Rs.3,574", D("3574")), ("39411 / 2", D("39411")),
])
def test_parse_amount(text, expected):
    assert parse_amount(text) == expected


def test_parse_amount_preserves_precision():
    assert str(parse_amount("1,054.00")) == "1054.00"


def test_secondary_number_flag():
    assert has_secondary_number("39411 / 2") and not has_secondary_number("3,430.24")


@pytest.mark.parametrize("text,expected", [
    ("07-Apr-2026", "2026-04-07"), ("21st Apr 2026", "2026-04-21"), ("25 SEP 26", "2026-09-25"),
    ("03-Apr-26", "2026-04-03"), ("13th Jul 2026", "2026-07-13"), ("2026-10-08", "2026-10-08"),
    ("03/08/26", "2026-08-03"), ("Till 21-Apr-2026", "2026-04-21"), ("garbage", None),
])
def test_parse_date(text, expected):
    assert parse_date(text) == expected


@pytest.mark.parametrize("text,expected", [
    ("Apr-26", "2026-04"), ("SEP 26", "2026-09"), ("JUL 2026", "2026-07"), ("2026-07", "2026-07"), ("04/26", "2026-04"),
    ("MAR 2026", "2026-03"),
])
def test_parse_month(text, expected):
    assert parse_month(text) == expected


def test_label_classification():
    assert classify_charge("Variable Upto 100 Units (Protected)") == "energy"
    assert classify_charge("FCA :Feb-26") == "fpa"
    assert classify_charge("Uniform Quarterly Adjustment") == "quarterly_adjustment"
    assert classify_charge("Additional Surcharge (PHL)") == "surcharge"
    assert classify_charge("Meter Rent") == "meter_rent"
    assert classify_charge("Subsidies") == "subsidy"
    assert classify_tax("Sales Tax u/s 3(1)*") == "gst"
    assert classify_tax("GST on FPA") == "gst"
    assert classify_tax("Electricity Duty") == "electricity_duty"
    assert classify_tax("MUCT (KMC)") == "municipal_tax"
    assert classify_tax("TV Fee") == "other_tax"


def test_to_level1_ke_standard():
    l1 = to_level1(raw_ke_standard())
    d = json.loads(l1.to_json_line())
    assert list(d) == LEVEL1_KEYS
    assert d["provider"] == "KE" and d["bill_month"] == "2026-04" and d["due_date"] == "2026-04-21"
    assert d["previous_reading"] == 1000 and d["current_reading"] == 1150 and d["units_consumed"] == 150
    assert [c["type"] for c in d["charges"]] == ["fixed", "energy", "energy", "quarterly_adjustment", "fpa"]
    assert [t["type"] for t in d["taxes"]] == ["electricity_duty", "gst", "municipal_tax"]  # zero line skipped
    assert d["arrears"] == -0.5 and d["payable_after_due_date"] == 3411  # highest late tier
    assert "Late Payment" not in json.dumps(d)


def test_subsidy_negative_and_total_fpa_summary_layout():
    raw = raw_ke_standard()
    raw["line_items"] = [
        {"label": "Total Electricity Charges", "printed_amount": "6102", "section": "summary", "is_subtotal": True, "suggested_type": "other", "units": None, "rate": None, "period": None},
        {"label": "Subsidies", "printed_amount": "3332", "section": "summary", "is_subtotal": False, "suggested_type": "subsidy", "units": None, "rate": None, "period": None},
        {"label": "Net Electricity Charges", "printed_amount": "2770", "section": "summary", "is_subtotal": True, "suggested_type": "other", "units": None, "rate": None, "period": None},
        {"label": "Arrears", "printed_amount": "0", "section": "dues_and_payable", "is_subtotal": False, "suggested_type": "other", "units": None, "rate": None, "period": None},
        {"label": "Total FPA", "printed_amount": "267", "section": "summary", "is_subtotal": False, "suggested_type": "fpa", "units": None, "rate": None, "period": None},
    ]
    d = json.loads(to_level1(raw).to_json_line())
    assert d["charges"] == [{"type": "subsidy", "amount": -3332}, {"type": "fpa", "amount": 267}]


def test_multi_register_readings_null():
    raw = raw_ke_standard()
    raw["meter_registers"] = [
        {"label": "Off Peak", "multiplier": None, "previous_reading": "1163.29", "current_reading": "1923.73", "units": "760.44", "mdi": None},
        {"label": "Peak", "multiplier": None, "previous_reading": "402.35", "current_reading": "542.85", "units": "140.5", "mdi": None}]
    d = json.loads(to_level1(raw).to_json_line())
    assert d["previous_reading"] is None and d["current_reading"] is None and d["units_consumed"] == 150


def test_not_to_be_paid_late_amount_is_null_and_cr_negative():
    raw = raw_ke_standard()
    raw["payable_within_due_date"] = "54770CR"
    raw["late_payment"] = [{"label": "Upto", "deadline": "03/08/26", "surcharge": "0", "payable": "NOT TO BE PAID"}]
    d = json.loads(to_level1(raw).to_json_line())
    assert d["payable_within_due_date"] == -54770 and d["payable_after_due_date"] is None


def test_level1_rejects_extra_keys_and_bad_enum():
    d = json.loads(to_level1(raw_ke_standard()).to_json_line())
    with pytest.raises(Exception):
        Level1.model_validate({**d, "consumer_id": "x"})
    bad = copy.deepcopy(d)
    bad["provider"] = "KESC"
    with pytest.raises(Exception):
        Level1.model_validate(bad)


def test_dumps_decimal_numbers_not_strings():
    s = dumps_decimal({"a": D("1054.00"), "b": D("-0.53"), "c": None, "d": [D("3")]})
    assert s == '{"a":1054.00,"b":-0.53,"c":null,"d":[3]}'
    assert json.loads(s)["a"] == 1054.0


def test_not_to_be_paid_overrides_numeric_zero_in_late_panel():
    raw = raw_ke_standard()
    raw["late_payment"] = [{"label": "L.P", "deadline": "Upto", "surcharge": "0", "payable": "0"},
                           {"label": "after", "deadline": "After", "surcharge": None, "payable": "NOT TO BE PAID"}]
    assert json.loads(to_level1(raw).to_json_line())["payable_after_due_date"] is None


def test_units_equal_to_one_register_is_not_a_total():
    raw = raw_ke_standard()
    raw["meter_registers"] = [
        {"label": "1", "multiplier": "1", "previous_reading": "11561", "current_reading": "12578", "units": "1,017", "mdi": None},
        {"label": "2", "multiplier": "1", "previous_reading": "3260", "current_reading": "3562", "units": "302", "mdi": None}]
    raw["units_consumed"] = "1,017"
    assert json.loads(to_level1(raw).to_json_line())["units_consumed"] is None
    raw["units_consumed"] = "1,319"  # a printed total that is not a single register stays
    assert json.loads(to_level1(raw).to_json_line())["units_consumed"] == 1319


def test_units_rows_in_charges_section_are_not_money():
    raw = raw_ke_standard()
    raw["line_items"].insert(0, {"label": "UNITS CONSUMED", "printed_amount": "89", "section": "charges",
                                 "is_subtotal": False, "suggested_type": "energy", "units": None, "rate": None, "period": None})
    d = json.loads(to_level1(raw).to_json_line())
    assert {"type": "energy", "amount": 89} not in d["charges"]
