"""Map a canonical (raw printed-text) extraction to the official Level 1 object.

All Level 1 conventions live here (documented in README "Level 1 conventions"):
* charges/taxes are classified by the SECTION they are printed in; label only decides the type.
* subtotal / summary / dues lines are never emitted as line items; blank and 0 lines are skipped.
* subsidies are negative; CR = negative; printed precision preserved; nothing recalculated.
* previous/current reading: only when the bill prints a single register; with several registers
  (TOU / net metering) there is no defensible single printed scalar, so null.
* payable_after_due_date = highest printed late-payment payable.
"""
from __future__ import annotations

import re
from decimal import Decimal

from app.extraction.parsing import parse_amount, parse_date, parse_month
from app.schemas.official import ChargeItem, Level1, TaxItem

# Lines that are subtotals / summaries / dues — never line items even if a model put them in a section.
_NOT_LINE = re.compile(
    r"total|net electricity|current bill|grand|payable|arrear|previous dues|remaining dues|opening balance|"
    r"payment|^adjustments?$|installment|instalment|deferred|w\.?\s*e\.?\s*credit|lock open|"
    r"late payment|\bl\.?p\.?\s*surcharge|\blps\b|net metering benefit|outstanding|balance|for current month|"
    r"^units?\b|units consumed|^taxes\b( and duties)?[\s\d.%()]*$|^electricity charges$|^govt?\.? charges$|^government charges$",
    re.I,
)
_SUBSIDY = re.compile(r"subsid|relief|tariff diff|\btd\b|govt\.? support|discount", re.I)

CHARGE_RULES = [
    ("subsidy", _SUBSIDY),
    ("fpa", re.compile(r"\bf\.?\s*p\.?\s*a\b|\bf\.?\s*c\.?\s*a\b|fuel", re.I)),
    ("quarterly_adjustment", re.compile(r"quarter|\bq\.?\s*t\.?\s*a\b|\buqa\b", re.I)),
    ("surcharge", re.compile(r"surcharge|\bphl\b|f\.?\s*c\.?\s*sur", re.I)),
    ("meter_rent", re.compile(r"meter rent|service rent|rent", re.I)),
    ("fixed", re.compile(r"fixed", re.I)),
    ("energy", re.compile(r"variable|cost of electricity|energy|units|peak|slab|e\.?\s*charges", re.I)),
]
TAX_RULES = [
    ("gst", re.compile(r"\bgst\b|g\.s\.t|sales tax|s\.?\s*tax", re.I)),
    ("electricity_duty", re.compile(r"electricity duty|\be\.?\s*d\b|elec\.? duty", re.I)),
    ("income_tax", re.compile(r"income tax|\bi\.?\s*tax\b|\bit\b|withholding", re.I)),
    ("municipal_tax", re.compile(r"muct|kmc|municipal|local|\bpst\b|town", re.I)),
    ("other_tax", re.compile(r".", re.I)),
]
CHARGE_TYPES = {"energy", "fixed", "fpa", "quarterly_adjustment", "surcharge", "meter_rent", "subsidy", "other"}
TAX_TYPES = {"gst", "electricity_duty", "income_tax", "municipal_tax", "other_tax"}


def classify_charge(label: str, suggested: str | None = None) -> str:
    for t, rx in CHARGE_RULES:
        if rx.search(label or ""):
            return t
    return suggested if suggested in CHARGE_TYPES else "other"


def classify_tax(label: str, suggested: str | None = None) -> str:
    for t, rx in TAX_RULES[:-1]:
        if rx.search(label or ""):
            return t
    return suggested if suggested in TAX_TYPES else "other_tax"


def is_line_item(li: dict) -> bool:
    label = (li.get("label") or "").strip()
    if not label or li.get("is_subtotal"):  # an unlabelled amount cannot be classified (misaligned row)
        return False
    if _SUBSIDY.search(label):  # 'Subsidies' is a real line even on summary layouts
        return True
    return not _NOT_LINE.search(label)


def charge_and_tax_lines(raw: dict) -> tuple[list[dict], list[dict]]:
    """Return (charges, taxes) as lists of dicts with label/type/amount (Decimal) — internal, with labels."""
    charges, taxes = [], []
    fpa_totals = []  # e.g. IESCO/LESCO 'Total FPA' printed as its own amount in the breakdown box
    fpa_rx = dict(CHARGE_RULES)["fpa"]
    for li in raw.get("line_items") or []:
        sec = li.get("section")
        label = li.get("label") or ""
        amt = parse_amount(li.get("printed_amount"))
        if amt is None or amt == 0:
            continue
        if sec != "taxes" and fpa_rx.search(label) and re.search(r"total", label, re.I) \
                and not re.search(r"tax|gst|duty", label, re.I):
            fpa_totals.append({"label": label, "type": "fpa", "amount": amt, "period": li.get("period")})
            continue
        if not is_line_item(li):
            continue
        if sec == "charges" or (sec in ("summary", "other") and _SUBSIDY.search(label)):
            t = classify_charge(label, li.get("suggested_type"))
            if t == "subsidy" and amt > 0:
                amt = -amt
            charges.append({"label": label, "type": t, "amount": amt, "period": li.get("period")})
        elif sec == "taxes":
            taxes.append({"label": label, "type": classify_tax(label, li.get("suggested_type")), "amount": amt})
    # A standalone 'Total FPA' is a real charge line only when no itemised FPA/FCA line exists
    # (otherwise it would duplicate a subtotal).
    if fpa_totals and not any(c["type"] == "fpa" for c in charges):
        charges.append(fpa_totals[0])
    return charges, taxes


def single_register(raw: dict) -> dict | None:
    regs = [r for r in (raw.get("meter_registers") or [])
            if parse_amount(r.get("previous_reading")) is not None or parse_amount(r.get("current_reading")) is not None]
    return regs[0] if len(regs) == 1 else None


def highest_late_payable(raw: dict) -> Decimal | None:
    tiers = raw.get("late_payment") or []
    # A bill that prints "NOT TO BE PAID" for the late amount (credit balance) has no late payable;
    # any numeric '0' in that panel is the L.P surcharge, not a payable.
    if any(re.search(r"not\s*to\s*be\s*paid", str(t.get("payable") or ""), re.I) for t in tiers):
        return None
    vals = [parse_amount(t.get("payable")) for t in tiers]
    vals = [v for v in vals if v is not None]
    return max(vals) if vals else None


def to_level1(raw: dict) -> Level1:
    charges, taxes = charge_and_tax_lines(raw)
    reg = single_register(raw)
    units = parse_amount(raw.get("units_consumed"))
    if units is None and reg is not None:
        units = parse_amount(reg.get("units"))
    # With several registers, a "units consumed" equal to just one register's units is that register's
    # figure, not a printed monthly total -> no defensible single value (documented convention).
    reg_units = [parse_amount(r.get("units")) for r in raw.get("meter_registers") or []]
    reg_units = [u for u in reg_units if u not in (None, 0)]
    if units is not None and len(reg_units) >= 2 and units in reg_units and units != sum(reg_units):
        units = None
    tariff = (raw.get("tariff") or "").strip() or None
    return Level1(
        provider=raw.get("provider") if raw.get("provider") in ("KE", "LESCO", "IESCO") else None,
        tariff=tariff,
        sanctioned_load_kw=parse_amount(raw.get("sanctioned_load")),
        bill_month=parse_month(raw.get("bill_month")),
        reading_date=parse_date(raw.get("reading_date")),
        issue_date=parse_date(raw.get("issue_date")),
        due_date=parse_date(raw.get("due_date")),
        previous_reading=parse_amount(reg.get("previous_reading")) if reg else None,
        current_reading=parse_amount(reg.get("current_reading")) if reg else None,
        units_consumed=units,
        charges=[ChargeItem(type=c["type"], amount=c["amount"]) for c in charges],
        total_charges=parse_amount(raw.get("total_charges")),
        taxes=[TaxItem(type=t["type"], amount=t["amount"]) for t in taxes],
        total_taxes=parse_amount(raw.get("total_taxes")),
        current_bill=parse_amount(raw.get("current_bill")),
        arrears=parse_amount(raw.get("arrears")),
        payable_within_due_date=parse_amount(raw.get("payable_within_due_date")),
        payable_after_due_date=highest_late_payable(raw),
    )
