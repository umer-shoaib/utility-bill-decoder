"""Provider-aware consistency rules.

Rules are SUPPORTING evidence only: they help choose between candidate readings and flag issues;
they never overwrite printed values. Tolerances are only for checks (bills round payable amounts).
Each rule returns pass / fail / skip with a human-readable detail.
"""
from __future__ import annotations

from decimal import Decimal

from app.extraction.normalizer import single_register
from app.extraction.parsing import parse_amount

TOL = Decimal("1.5")      # line sums vs printed subtotals
PAY_TOL = Decimal("2.0")  # payable amounts are rounded to whole rupees on most bills


def _d(v):
    return None if v is None else Decimal(str(v))


def _sum(items):
    return sum((_d(i["amount"]) for i in items), Decimal(0))


def run_rules(l1: dict, raw: dict | None = None) -> list[dict]:
    raw = raw or {}
    out: list[dict] = []

    def add(rule, ok, detail, skip=False):
        out.append({"rule": rule, "status": "skip" if skip else ("pass" if ok else "fail"), "detail": detail})

    # R1 meter arithmetic (single register)
    reg = single_register(raw) if raw else None
    prev, cur, units = _d(l1.get("previous_reading")), _d(l1.get("current_reading")), _d(l1.get("units_consumed"))
    if prev is not None and cur is not None and units is not None:
        mf = parse_amount(reg.get("multiplier")) if reg else None
        mf = mf if mf not in (None, 0) else Decimal(1)
        diff = (cur - prev) * mf
        add("reading_difference", abs(diff - units) <= Decimal("1"), f"(current {cur} - previous {prev}) x MF {mf} = {diff} vs units {units}")
    else:
        add("reading_difference", True, "readings or units not available", skip=True)

    # R2/R3 itemised lines vs printed subtotals (only meaningful when the bill itemises)
    tc, tt = _d(l1.get("total_charges")), _d(l1.get("total_taxes"))
    ch, tx = l1.get("charges") or [], l1.get("taxes") or []
    non_sub = [c for c in ch if c["type"] != "subsidy"]
    if tc is not None and len(non_sub) >= 3:
        s_all, s_ns = _sum(ch), _sum(non_sub)
        ok = abs(s_all - tc) <= TOL or abs(s_ns - tc) <= TOL
        add("charges_sum", ok, f"sum(charges)={s_all} (excl. subsidy {s_ns}) vs total_charges {tc}")
    else:
        add("charges_sum", True, "charges not itemised", skip=True)
    if tt is not None and len(tx) >= 2:
        add("taxes_sum", abs(_sum(tx) - tt) <= TOL, f"sum(taxes)={_sum(tx)} vs total_taxes {tt}")
    else:
        add("taxes_sum", True, "taxes not itemised", skip=True)

    # R4 current bill = charges (+subsidy) + taxes  [+/- separately printed "Total FPA" on DISCO layouts:
    #    legacy LESCO prints Current Bill excluding FPA and adds Total FPA (incl. its taxes) to the payable]
    import re as _re
    total_fpa = next((parse_amount(li.get("printed_amount")) for li in (raw.get("line_items") or [])
                      if _re.search(r"total\s*f\.?p\.?a", li.get("label") or "", _re.I)
                      and parse_amount(li.get("printed_amount")) is not None), None)
    cb = _d(l1.get("current_bill"))
    if cb is not None and tc is not None and tt is not None:
        sub = sum((_d(c["amount"]) for c in ch if c["type"] == "subsidy"), Decimal(0))
        net = parse_amount(raw.get("net_charges")) if raw else None
        options = {tc + tt, tc + sub + tt}
        if net is not None:
            options.add(net + tt)
        if total_fpa is not None:
            options |= {o - total_fpa for o in list(options)}
        add("current_bill_composition", any(abs(cb - o) <= TOL for o in options),
            f"current_bill {cb} vs charges+taxes options {sorted(options)}")
    else:
        add("current_bill_composition", True, "missing totals", skip=True)

    # R5 payable within due date ~= current bill + arrears (+ separately billed FPA)
    pw, ar = _d(l1.get("payable_within_due_date")), _d(l1.get("arrears"))
    if pw is not None and cb is not None:
        base = cb + (ar or 0)
        fpa_extra = sum((_d(c["amount"]) for c in ch if c["type"] == "fpa"), Decimal(0))
        cands = {base, base + fpa_extra}
        if total_fpa is not None:
            cands.add(base + total_fpa)
        ok = any(abs(pw - c) <= PAY_TOL for c in cands) or (pw == 0 and base <= 0)
        add("payable_composition", ok, f"payable {pw} vs current_bill+arrears {base} (+fpa {fpa_extra})")
    else:
        add("payable_composition", True, "missing payable/current bill", skip=True)

    # R6 late payable >= payable within (for positive dues)
    pa = _d(l1.get("payable_after_due_date"))
    if pa is not None and pw is not None and pw > 0:
        add("late_payable_order", pa >= pw, f"payable_after {pa} >= payable_within {pw}")
    else:
        add("late_payable_order", True, "n/a", skip=True)

    # R7 date ordering
    rd, isd, dd = l1.get("reading_date"), l1.get("issue_date"), l1.get("due_date")
    if rd and isd and dd:
        add("date_order", rd <= isd <= dd, f"reading {rd} <= issue {isd} <= due {dd}")
    elif isd and dd:
        add("date_order", isd <= dd, f"issue {isd} <= due {dd}")
    else:
        add("date_order", True, "dates missing", skip=True)

    # R8 bill month close to reading/issue date
    bm = l1.get("bill_month")
    ref = rd or isd
    if bm and ref:
        y, m = int(bm[:4]), int(bm[5:7])
        ry, rm = int(ref[:4]), int(ref[5:7])
        gap = (ry * 12 + rm) - (y * 12 + m)
        add("bill_month_vs_dates", 0 <= gap <= 1, f"bill_month {bm} vs reading/issue {ref}")
    else:
        add("bill_month_vs_dates", True, "n/a", skip=True)

    # R9 subsidy sign
    subs = [c for c in ch if c["type"] == "subsidy"]
    add("subsidy_negative", all(_d(c["amount"]) < 0 for c in subs), "subsidy lines are negative", skip=not subs)
    return out


def rule_balance(rules: list[dict]) -> int:
    return sum(1 for r in rules if r["status"] == "pass") - sum(1 for r in rules if r["status"] == "fail")


def history_issues(usage_history: list[dict]) -> list[dict]:
    months = [h.get("month") for h in usage_history if h.get("month")]
    issues = []
    if len(months) != len(set(months)):
        issues.append({"rule": "history_duplicates", "status": "fail", "detail": "duplicate months in history"})
    if months != sorted(months):
        issues.append({"rule": "history_order", "status": "fail", "detail": "history months not chronological"})
    return issues
