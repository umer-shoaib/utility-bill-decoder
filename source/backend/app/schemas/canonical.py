"""Rich canonical extraction schema.

The vision models return *printed text* for every value plus the section it came from. This is
richer than Level 1 (meter registers, all line items with section, late-payment tiers, FPA details,
usage and payment history, net-metering evidence) and feeds both the Level 1 mapper and the
Level 2 reasoning tools. The JSON Schema below is strict-mode compatible (OpenAI) and accepted by
Gemini `response_json_schema`.
"""
from __future__ import annotations

from typing import Any

SCHEMA_VERSION = "canon-v3"

LINE_TYPES = ["energy", "fixed", "fpa", "quarterly_adjustment", "surcharge", "meter_rent", "subsidy",
              "gst", "electricity_duty", "income_tax", "municipal_tax", "other_tax", "other"]
SECTIONS = ["charges", "taxes", "summary", "dues_and_payable", "other"]


def _s(desc: str) -> dict:
    return {"type": ["string", "null"], "description": desc}


def _obj(props: dict[str, Any], desc: str = "") -> dict:
    o = {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}
    if desc:
        o["description"] = desc
    return o


def _arr(item: dict, desc: str) -> dict:
    return {"type": "array", "items": item, "description": desc}


EXTRACTION_SCHEMA: dict = _obj({
    "provider": {"type": ["string", "null"], "enum": ["KE", "LESCO", "IESCO", None],
                 "description": "KE for K-Electric (KESC), LESCO, IESCO."},
    "layout": {"type": "string", "enum": ["ke_standard", "ke_net_metering", "ke_time_of_use", "lesco_modern",
                                          "lesco_legacy", "iesco_modern", "iesco_legacy", "other"]},
    "tariff": _s("Tariff code exactly as printed, e.g. 'A1-R', 'A-1a(01)', 'A-2a(04)'. Not the tariff category."),
    "tariff_category": _s("Printed tariff category / customer category, e.g. DOMESTIC, COMMERCIAL, Protected."),
    "customer_type": _s("Printed customer type / status code if any, e.g. 'NM', 'STAR'."),
    "sanctioned_load": _s("Printed sanctioned load value (Sanc Load / S.Load / San Load). NOT connected load, NOT MDI."),
    "connected_load": _s("Printed connected load (Conn Load) if any."),
    "bill_month": _s("Billing month as printed, e.g. 'Apr-26', 'SEP 26', 'JUL 2026'."),
    "reading_date": _s("Meter reading date as printed."),
    "issue_date": _s("Bill issue date as printed."),
    "due_date": _s("Due date as printed (last date to pay without late surcharge)."),
    "meter_registers": _arr(_obj({
        "label": _s("Register label as printed, e.g. 'Energy', 'Energy - Off Peak', 'Import Energy Peak', or row number."),
        "multiplier": _s("MF / multiplier as printed"),
        "previous_reading": _s("Previous reading as printed"),
        "current_reading": _s("Current/present reading as printed"),
        "units": _s("Units for this register as printed"),
        "mdi": _s("MDI (kW) for this register if printed"),
    }), "Every meter-reading row exactly as printed, in printed order."),
    "units_consumed": _s("Total units billed for the current month as printed (e.g. headline 'Current Month 151 units', "
                         "or the UNITS figure of the meter section when there is a single register)."),
    "line_items": _arr(_obj({
        "label": _s("Line label as printed (English part)."),
        "printed_amount": _s("Amount exactly as printed including sign, commas, decimals, CR suffix."),
        "section": {"type": "string", "enum": SECTIONS,
                    "description": "charges = electricity charges section lines (above the charges subtotal); "
                                   "taxes = tax / government / duties section lines; summary = subtotals & "
                                   "breakdown summary lines (Total Electricity Charges, Net Electricity Charges, "
                                   "Taxes total, Current Bill); dues_and_payable = arrears, previous dues, opening "
                                   "balance, payments, net-metering benefit, payable; other = anything else."},
        "is_subtotal": {"type": "boolean", "description": "true if the line is a printed subtotal/total of other lines."},
        "suggested_type": {"type": "string", "enum": LINE_TYPES},
        "units": _s("Units column value if printed"),
        "rate": _s("Rate column value if printed"),
        "period": _s("Period/month printed in the label, e.g. 'Feb-26' for 'FCA :Feb-26'"),
    }), "EVERY printed line of the bill-calculation / charges breakdown / tax / government sections, top to bottom, "
        "including subtotal lines (flagged is_subtotal) and lines printed as 0 or blank (printed_amount null)."),
    "total_charges": _s("Printed electricity-charges subtotal (e.g. 'Electricity Charges' subtotal on KE, "
                        "'Total Electricity Charges' on LESCO/IESCO). null if none printed."),
    "net_charges": _s("Printed 'Net Electricity Charges' (after subsidy) if printed."),
    "total_taxes": _s("Printed taxes subtotal (e.g. 'Taxes and Duties', 'Taxes', total of government charges)."),
    "current_bill": _s("Printed amount for this month's bill (Current Bill / Electricity Charges for current month / "
                       "Current Bill Amount). Not the payable, not arrears."),
    "arrears": _s("Previous dues / arrears carried forward exactly as printed (KE: 'Previous Dues'). null if blank."),
    "payable_within_due_date": _s("Amount payable within due date as printed (with CR if printed)."),
    "late_payment": _arr(_obj({
        "label": _s("Label of the late-payment tier as printed"),
        "deadline": _s("Date/period text for this tier as printed"),
        "surcharge": _s("Late payment surcharge amount for this tier as printed"),
        "payable": _s("Total payable for this tier as printed (or text such as 'NOT TO BE PAID')"),
    }), "Each printed late-payment tier (L.P surcharge and payable after due date)."),
    "fpa": _arr(_obj({
        "label": _s("Label, e.g. 'FCA :Feb-26', 'Total FPA', 'F.P.A'"),
        "period": _s("Reference month printed for the adjustment, if any"),
        "amount": _s("Amount as printed"),
        "units": _s("Units if printed"),
        "rate": _s("Rate if printed"),
        "where": _s("Where on the bill it is printed (section name)"),
    }), "Every fuel price / fuel charges adjustment (FPA/FCA) mention with amount, including notes/message text."),
    "net_metering_evidence": _arr({"type": "string"},
                                  "Exact printed text that indicates net metering / solar (e.g. 'NET METERING "
                                  "CONNECTION', 'Net Metering Benefit', 'Import/Export Energy', customer type 'NM'). "
                                  "Empty if none."),
    "usage_history": _arr(_obj({
        "month": _s("Month as YYYY-MM (infer the year from printed year headings/order)"),
        "printed_month": _s("Month text as printed"),
        "units": _s("Units as printed (keep minus sign)"),
        "is_current_month": {"type": "boolean"},
    }), "Consumption history (table or bar-chart labels) in chronological order, including the current month if shown."),
    "payment_history": _arr(_obj({
        "month": _s("Bill month as YYYY-MM"),
        "billed_amount": _s("Billed amount as printed (keep sign)"),
        "payment": _s("Payment amount as printed; null if blank"),
        "pay_date": _s("Payment date as printed"),
    }), "Billing/payment history rows as printed, chronological order."),
    "other_facts": _arr(_obj({"label": _s("label"), "value": _s("value as printed")}),
                        "Other useful non-identifying billing facts: percentages shown, subsidy notes, notices, "
                        "protected/unprotected status, installment, deferred amount, etc."),
    "uncertain_fields": _arr({"type": "string"},
                             "Names of fields you could not read confidently (obscured, blurred, overlapping)."),
})
