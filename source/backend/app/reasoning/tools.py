"""Deterministic reasoning tools (one per official question + reusable helpers for chat).

Every tool returns {"facts": {...}, "draft": str, "assumptions": [...], "missing": [...]}.
`draft` is a complete, grounded English answer built only from bill facts; the LLM may rephrase it
but its numbers are verified against these facts (see answer.py). Decimal everywhere; zero
denominators, missing values and signed (net-metering / credit) values are handled explicitly.
"""
from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal

from app.extraction.parsing import parse_amount
from app.forecasting.forecast import forecast
from app.reasoning.facts import BillFacts, add_months, fmt_num, fmt_pkr, month_name, pct, q2

D0 = Decimal(0)


def _res(draft: str, facts: dict | None = None, assumptions=None, missing=None) -> dict:
    return {"draft": draft, "facts": facts or {}, "assumptions": assumptions or [], "missing": missing or []}


def _u(d) -> str:
    return f"{fmt_num(d)} units"


def _no_units_text(f: BillFacts) -> str:
    """Explain why there is no single current-month unit figure, citing printed registers."""
    regs = [r for r in f.raw.get("meter_registers") or [] if r.get("units")]
    if len(regs) > 1:
        lst = "; ".join(f"{(r.get('label') or 'register').strip()}: {r['units']}" for r in regs[:5])
        return (f"The bill prints {len(regs)} separate meter registers ({lst} units) but no single total for the month"
                + (", as is usual on net-metered bills" if f.net_metering else "") + ", so there is no one current-month figure to use.")
    return "The bill does not clearly print the current month's units."


def _date_txt(iso: str | None) -> str | None:
    if not iso:
        return None
    from datetime import date
    d = date.fromisoformat(iso)
    return f"{d.day} {d.strftime('%B')} {d.year}"


def _net_note(f: BillFacts) -> str:
    if f.net_metering and any(h.units is not None and h.units < 0 for h in f.history):
        return (" Note: this is a net-metered connection, so the history shows NET units (imported minus exported); "
                "negative values mean you exported more than you used, not that your usage was negative.")
    if f.net_metering:
        return " Note: this is a net-metered connection, so the printed units may be net of solar export."
    return ""


# ------------------------------------------------------------------ Q1
def q1_net_metering(f: BillFacts) -> dict:
    c = f.classification
    regs = [(r.get("label") or "").strip() for r in f.raw.get("meter_registers") or []]
    ev = c.get("net_metering_evidence") or []
    facts = {"net_metering": c.get("net_metering"), "evidence": ev, "registers": regs,
             "time_of_use": c.get("time_of_use"), "customer_type": f.raw.get("customer_type")}
    if c.get("net_metering"):
        draft = ("This is a net-metered (solar) connection. The bill shows explicit net-metering evidence: "
                 + "; ".join(f'"{e}"' for e in ev[:4]) + ".")
        if len(regs) > 1:
            draft += f" It also prints {len(regs)} separate meter registers ({', '.join(r for r in regs if r)[:160]}), which is typical of import/export metering."
        neg = [h for h in f.history if h.units is not None and h.units < 0]
        if neg:
            draft += f" The usage history also contains {len(neg)} month(s) with negative net units, meaning exported solar energy exceeded imports."
    else:
        draft = "This appears to be a standard (non-net-metered) connection."
        reasons = ["no net-metering label, export register or net-metering benefit/credit line is printed"]
        if len(regs) <= 1:
            reasons.append(f"there is a single meter register{(' (' + regs[0] + ')') if regs and regs[0] else ''}")
        if c.get("time_of_use"):
            reasons.append("the bill shows peak/off-peak registers, but time-of-use metering by itself does not mean solar")
        if f.history and all(h.units is None or h.units >= 0 for h in f.history):
            reasons.append("all historical units are positive (no exported-energy months)")
        draft += " How I can tell: " + "; ".join(reasons) + "."
    return _res(draft, facts)


# ------------------------------------------------------------------ Q2
def q2_highest_month(f: BillFacts) -> dict:
    prior = [h for h in f.prior_months(12) if h.units is not None]
    if not prior:
        return _res("The bill does not print a usable consumption history, so I cannot tell which month was highest.",
                    missing=["usage history"])
    mx = max(h.units for h in prior)
    top = [h for h in prior if h.units == mx]
    names = " and ".join(month_name(h.month) for h in top)
    span = f"{month_name(prior[0].month)} to {month_name(prior[-1].month)}"
    draft = (f"In the {len(prior)} months before this bill ({span}), the highest consumption was {_u(mx)} in {names}"
             + (" (a tie)" if len(top) > 1 else "") + ".")
    cur = f.current_units
    facts = {"window": [h.month for h in prior], "max_units": str(mx), "max_months": [h.month for h in top],
             "current_month": f.bill_month, "current_units": str(cur) if cur is not None else None}
    if cur is not None and f.bill_month:
        if cur > mx:
            draft += f" If you include the current month ({month_name(f.bill_month)}, {_u(cur)}), the current month would be the highest."
        else:
            draft += f" The current month ({month_name(f.bill_month)}) used {_u(cur)}, so including it does not change the answer."
    if len(prior) < 12:
        draft += f" Only {len(prior)} previous months are printed on the bill."
    return _res(draft + _net_note(f), facts)


# ------------------------------------------------------------------ Q3
_PERIOD_RX = re.compile(r"([A-Za-z]{3,9})[\s\-:']*(\d{2,4})")


def _period_text(p: str | None) -> str | None:
    if not p:
        return None
    from app.extraction.parsing import parse_month
    m = parse_month(p)
    return month_name(m) if m else p


def q3_fpa(f: BillFacts) -> dict:
    lines = [c for c in f.charges if c["type"] == "fpa"]
    fpa_raw = f.raw.get("fpa") or []
    tax_on_fpa = [t for t in f.taxes if re.search(r"fpa|fca|fuel", t.get("label") or "", re.I)]
    if not lines and not fpa_raw:
        return _res("The bill does not show any fuel price adjustment (FPA/FCA) line, so no fuel adjustment is "
                    "visible on this bill.", missing=["FPA line"])
    parts, facts_lines = [], []
    printed_periods = {x.get("period").strip() for x in fpa_raw if x.get("period")}
    single_period = next(iter(printed_periods)) if len(printed_periods) == 1 else None
    for c in lines:
        period = c.get("period") or next((x.get("period") for x in fpa_raw
                                          if parse_amount(x.get("amount")) == c["amount"] and x.get("period")), None)
        if not period:
            m = _PERIOD_RX.search(c.get("label") or "")
            period = m.group(0) if m and re.search(r"fca|fpa", c.get("label") or "", re.I) and not re.search(r"total", m.group(0), re.I) else None
        from_note = False
        if not period and single_period:  # the only FPA reference month printed anywhere on the bill
            period, from_note = single_period, True
        ptxt = _period_text(period)
        if from_note and ptxt:
            ptxt += " (month taken from the FPA note printed on the bill)"
        facts_lines.append({"label": c["label"], "amount": str(c["amount"]), "period": period})
        detail = next((x for x in fpa_raw if parse_amount(x.get("amount")) == c["amount"]), {})
        extra = ""
        if detail.get("units") and detail.get("rate"):
            extra = f" ({detail['units']} units x {detail['rate']} per unit, as printed)"
        parts.append(f"{fmt_pkr(c['amount'])} labelled \"{c['label']}\"{extra}"
                     + (f", which relates to {ptxt} consumption" if ptxt else ", and the bill does not print which month it relates to"))
    if not parts:  # FPA only mentioned in notes / summary
        for x in fpa_raw:
            amt = parse_amount(x.get("amount"))
            if amt is not None:
                ptxt = _period_text(x.get("period"))
                facts_lines.append({"label": x.get("label"), "amount": str(amt), "period": x.get("period")})
                parts.append(f"{fmt_pkr(amt)} ({x.get('label')}, printed in {x.get('where') or 'the bill'})"
                             + (f" for {ptxt}" if ptxt else ""))
    total = sum((parse_amount(x["amount"]) for x in facts_lines), D0)
    draft = "Fuel adjustment on this bill: " + "; ".join(parts) + "."
    if len(facts_lines) > 1:
        draft += f" Together these come to {fmt_pkr(total)}."
    if tax_on_fpa:
        draft += " Separately, tax on the FPA is charged: " + "; ".join(
            f"{t['label']} {fmt_pkr(t['amount'])}" for t in tax_on_fpa) + "."
    if f.bill_month:
        draft += f" Note the adjustment month can differ from the billing month ({month_name(f.bill_month)})."
    notes = [x for x in fpa_raw if (x.get("where") or "").lower().startswith(("message", "note"))]
    if notes:
        draft += " The bill's notes also mention: " + "; ".join(f"{x.get('label')}" for x in notes[:2]) + "."
    return _res(draft, {"fpa_lines": facts_lines, "total": str(total), "tax_on_fpa": [str(t["amount"]) for t in tax_on_fpa]})


# ------------------------------------------------------------------ Q4
def q4_late_surcharge(f: BillFacts) -> dict:
    pw = parse_amount(f.level1.get("payable_within_due_date"))
    due = f.level1.get("due_date")
    tiers = f.raw.get("late_payment") or []
    rows = []
    for t in tiers:
        sur, pay = parse_amount(t.get("surcharge")), parse_amount(t.get("payable"))
        calc = None
        if sur is None and pay is not None and pw is not None:
            calc = pay - pw
        rows.append({"label": t.get("label"), "deadline": t.get("deadline"), "surcharge": str(sur) if sur is not None else None,
                     "payable": str(pay) if pay is not None else (t.get("payable") or None),
                     "calculated_difference": str(calc) if calc is not None else None})
    facts = {"payable_within_due_date": str(pw) if pw is not None else None, "due_date": due, "tiers": rows}
    due_txt = f" by the due date ({_date_txt(due)})" if due else ""
    if pw is not None and pw <= 0:
        draft = (f"No late payment surcharge applies to this bill: the amount payable{due_txt} is {fmt_pkr(pw)}"
                 + (" (a credit balance)" if pw < 0 else "") + ", so there is nothing to pay.")
        printed = [r for r in rows if r["surcharge"] or r["payable"]]
        if printed:
            draft += " The late-payment section prints: " + "; ".join(
                f"{r['deadline'] or r['label'] or 'late tier'}: surcharge {r['surcharge'] if r['surcharge'] is not None else 'not printed'}, payable {r['payable']}"
                for r in printed) + "."
        return _res(draft, facts)
    if not rows:
        return _res(f"The bill does not print any late-payment surcharge or late payable amount. The amount payable{due_txt} is {fmt_pkr(pw)}.",
                    facts, missing=["late payment tiers"])
    parts = []
    for r in rows:
        when = r["deadline"] or r["label"] or "after the due date"
        if r["surcharge"] is not None:
            s = f"if paid {when}: surcharge {fmt_pkr(Decimal(r['surcharge']))}"
        elif r["calculated_difference"] is not None:
            s = f"if paid {when}: about {fmt_pkr(Decimal(r['calculated_difference']))} extra (calculated as the late payable minus the on-time payable; the surcharge itself is not printed)"
        else:
            s = f"if paid {when}"
        if r["payable"] is not None:
            try:
                s += f", making the total payable {fmt_pkr(Decimal(r['payable']))}"
            except Exception:  # noqa: BLE001
                s += f", payable printed as '{r['payable']}'"
        parts.append(s)
    draft = (f"If you pay on time{due_txt} you pay {fmt_pkr(pw)}. Late payment adds a surcharge: " + "; ".join(parts) + ".")
    pcts = [lbl for lbl in (t.get("label") or "" for t in tiers) if "%" in lbl]
    if pcts:
        draft += " The bill labels these tiers as: " + "; ".join(pcts) + "."
    return _res(draft, facts)


# ------------------------------------------------------------------ Q5
def q5_same_month_last_year(f: BillFacts) -> dict:
    if not f.bill_month or f.current_units is None:
        ly = add_months(f.bill_month, -12) if f.bill_month else None
        prev = f.units_for(ly) if ly else None
        extra = (f" For reference, the history shows {_u(prev)} for {month_name(ly)}." if prev is not None else "")
        return _res(_no_units_text(f) + " So I cannot compare this month with the same month last year." + extra + _net_note(f),
                    {"last_year_units": str(prev) if prev is not None else None}, missing=["current units"])
    ly = add_months(f.bill_month, -12)
    prev = f.units_for(ly)
    facts = {"current_month": f.bill_month, "current_units": str(f.current_units), "last_year_month": ly,
             "last_year_units": str(prev) if prev is not None else None}
    if prev is None:
        hist_span = f" (it covers {month_name(f.history[0].month)} to {month_name(f.history[-1].month)})" if f.history else ""
        return _res(f"This month ({month_name(f.bill_month)}) you used {_u(f.current_units)}, but the bill's history does not "
                    f"include {month_name(ly)}{hist_span}, so a same-month-last-year comparison is not possible from this bill."
                    + _net_note(f), facts, missing=[f"units for {ly}"])
    diff = f.current_units - prev
    p = pct(diff, abs(prev)) if prev != 0 else None
    facts.update({"difference": str(diff), "percent": str(p) if p is not None else None})
    if diff > 0:
        verdict = f"Yes. You used {_u(f.current_units)} in {month_name(f.bill_month)} versus {_u(prev)} in {month_name(ly)}, {fmt_num(diff)} units more"
    elif diff < 0:
        verdict = f"No. You used {_u(f.current_units)} in {month_name(f.bill_month)} versus {_u(prev)} in {month_name(ly)}, {fmt_num(-diff)} units less"
    else:
        verdict = f"No change: {_u(f.current_units)} in both {month_name(f.bill_month)} and {month_name(ly)}"
    verdict += f" ({'+' if p and p > 0 else ''}{p}%)." if p is not None and diff != 0 else "."
    return _res(verdict + _net_note(f), facts)


# ------------------------------------------------------------------ Q6
def q6_average(f: BillFacts) -> dict:
    prior = [h for h in f.prior_months(12) if h.units is not None]
    if not prior:
        return _res("The bill does not print a consumption history, so I cannot calculate an average.",
                    missing=["usage history"])
    avg = q2(sum(h.units for h in prior) / len(prior))
    span = f"{month_name(prior[0].month)} to {month_name(prior[-1].month)}"
    facts = {"n": len(prior), "average": str(avg), "window": [h.month for h in prior],
             "total": str(sum(h.units for h in prior))}
    draft = (f"Your average monthly consumption over the {len(prior)} months before this bill ({span}) is "
             f"{fmt_num(avg, 2)} units (total {fmt_num(sum(h.units for h in prior))} units / {len(prior)}). "
             f"The current month is excluded from this average.")
    if f.current_units is not None:
        diff = f.current_units - avg
        p = pct(diff, abs(avg))
        facts.update({"current_units": str(f.current_units), "difference": str(q2(diff)),
                      "percent": str(p) if p is not None else None})
        word = "above" if diff > 0 else "below" if diff < 0 else "equal to"
        draft += (f" This month you used {_u(f.current_units)}, which is {fmt_num(abs(q2(diff)), 2)} units {word} "
                  f"the average" + (f" ({'+' if diff > 0 else ''}{p}%)." if p is not None and diff != 0 else "."))
    else:
        draft += " " + _no_units_text(f) + " So this month cannot be compared with the average."
    return _res(draft + _net_note(f), facts)


# ------------------------------------------------------------------ Q7
def q7_summer_winter(f: BillFacts) -> dict:
    # Window: the (up to) 12 history months before this bill; the current month fills a season month only if
    # that calendar month is missing from the window (so years are not double-counted).
    window = {h.month: h.units for h in f.prior_months(12) if h.units is not None}
    if not window:
        return _res("The bill does not print a consumption history, so I cannot compare summer and winter.",
                    missing=["usage history"])
    latest: dict[int, tuple[str, Decimal]] = {}
    for m in sorted(window):
        latest[int(m[5:7])] = (m, window[m])
    if f.bill_month and f.current_units is not None and int(f.bill_month[5:7]) not in latest:
        latest[int(f.bill_month[5:7])] = (f.bill_month, f.current_units)
    series = dict(latest.values())
    summer = [latest[k] for k in (6, 7, 8) if k in latest]
    winter = [latest[k] for k in (12, 1, 2) if k in latest]
    facts = {"summer": {m: str(v) for m, v in summer}, "winter": {m: str(v) for m, v in winter}}
    if not summer or not winter:
        return _res("The bill's history does not include both summer (June-August) and winter (December-February) months, "
                    "so I cannot compare them.", facts, missing=["seasonal months"])
    s_tot, w_tot = sum(v for _, v in summer), sum(v for _, v in winter)
    s_avg, w_avg = q2(s_tot / len(summer)), q2(w_tot / len(winter))
    lst = lambda xs: ", ".join(f"{month_name(m)} {fmt_num(v)}" for m, v in xs)  # noqa: E731
    facts.update({"summer_total": str(s_tot), "winter_total": str(w_tot), "summer_avg": str(s_avg),
                  "winter_avg": str(w_avg), "complete": len(summer) == 3 and len(winter) == 3})
    if len(summer) == 3 and len(winter) == 3:
        diff = s_tot - w_tot
        draft = (f"Summer (June-August): {fmt_num(s_tot)} units ({lst(summer)}). Winter (December-February): "
                 f"{fmt_num(w_tot)} units ({lst(winter)}). You use {fmt_num(abs(diff))} units "
                 f"{'more' if diff >= 0 else 'less'} in summer than in winter, i.e. about {fmt_num(abs(q2(s_avg - w_avg)), 2)} "
                 f"units per month ({fmt_num(s_avg, 2)} vs {fmt_num(w_avg, 2)} average per month).")
    else:
        diff = s_avg - w_avg
        draft = (f"The history only covers part of these seasons, so I compared monthly averages: summer months shown "
                 f"({lst(summer)}) average {fmt_num(s_avg, 2)} units; winter months shown ({lst(winter)}) average "
                 f"{fmt_num(w_avg, 2)} units. Summer is about {fmt_num(abs(diff), 2)} units per month "
                 f"{'higher' if diff >= 0 else 'lower'} than winter. (Missing months were not estimated.)")
    used_current = f.bill_month in series
    draft += (f" I used the 12 months of history printed before this bill"
              + (f", plus the current month ({month_name(f.bill_month)}) because that calendar month is not otherwise shown."
                 if used_current else "."))
    return _res(draft + _net_note(f), facts)


# ------------------------------------------------------------------ Q8
def q8_payments(f: BillFacts) -> dict:
    rows = [r for r in f.payments if r.month]
    arrears = parse_amount(f.level1.get("arrears"))
    facts = {"rows": [{"month": r.month, "billed": str(r.billed) if r.billed is not None else None,
                       "payment": str(r.payment) if r.payment is not None else None} for r in rows],
             "arrears": str(arrears) if arrears is not None else None}
    if not rows:
        return _res("The bill does not print a payment history, so I cannot say whether every bill was paid."
                    + (f" It shows previous dues (arrears) of {fmt_pkr(arrears)}." if arrears not in (None, D0) else ""),
                    facts, missing=["payment history"])
    full, partial, unpaid, credit, over = [], [], [], [], []
    for r in rows:
        if r.billed is not None and r.billed <= 0:
            credit.append(r)
        elif r.payment is None or r.payment == 0:
            unpaid.append(r)
        elif r.billed is not None and r.payment + Decimal("1") < r.billed:
            partial.append(r)
        else:
            (over if r.billed is not None and r.payment > r.billed + Decimal("1") else full).append(r)
    mn = lambda xs: ", ".join(month_name(r.month) for r in xs)  # noqa: E731
    span = f"{len(rows)} billing month(s) ({month_name(rows[0].month)} to {month_name(rows[-1].month)})"
    parts = []
    if full:
        parts.append(f"paid in full (to within PKR 1): {mn(full)}")
    if over:
        parts.append(f"paid more than the billed amount (likely clearing earlier dues): " + ", ".join(
            f"{month_name(r.month)} (billed {fmt_pkr(r.billed)}, paid {fmt_pkr(r.payment)})" for r in over))
    if partial:
        parts.append("paid less than billed: " + ", ".join(
            f"{month_name(r.month)} (billed {fmt_pkr(r.billed)}, paid {fmt_pkr(r.payment)})" for r in partial))
    if unpaid:
        parts.append("no payment recorded: " + ", ".join(
            f"{month_name(r.month)} (billed {fmt_pkr(r.billed) if r.billed is not None else 'amount not readable'}, "
            f"payment {'blank' if r.payment is None else fmt_pkr(r.payment)})" for r in unpaid))
    if credit:
        parts.append(f"bill was zero or a credit, so no payment was due: {mn(credit)}")
    if not unpaid and not partial:
        verdict = "Yes, based on the payment records printed on the bill, every bill shown was paid."
    elif credit and not partial and len(unpaid) == 0:
        verdict = "Yes, no bill shown was left unpaid."
    else:
        verdict = f"Not every bill: {len(unpaid) + len(partial)} of the {len(rows)} months shown have no payment or a partial payment."
    draft = f"{verdict} The bill shows {span}: " + "; ".join(parts) + "."
    if len(rows) < 12:
        draft += (f" Note: this bill prints only {len(rows)} payment record(s), not 12 months, so I cannot confirm "
                  f"payments for the other months.")
    if arrears is not None and arrears != 0:
        draft += (f" The current bill carries previous dues of {fmt_pkr(arrears)}"
                  + (" (a credit in your favour)." if arrears < 0 else ", which indicates some earlier amounts were not fully paid."))
    elif arrears == 0:
        draft += " The current bill shows no arrears carried forward."
    if credit and f.net_metering:
        draft += " Negative bill amounts reflect net-metering credits."
    facts.update({"full": [r.month for r in full], "over": [r.month for r in over], "partial": [r.month for r in partial],
                  "unpaid": [r.month for r in unpaid], "credit": [r.month for r in credit]})
    return _res(draft, facts)


# ------------------------------------------------------------------ Q9
def q9_last3(f: BillFacts) -> dict:
    pts = [h for h in f.series_with_current() if h.units is not None][-3:]
    if len(pts) < 2:
        return _res("The bill does not show enough monthly history to describe a 3-month trend.",
                    missing=["usage history"])
    changes = [pts[i].units - pts[i - 1].units for i in range(1, len(pts))]
    seq = ", ".join(f"{month_name(h.month)}: {fmt_num(h.units)}" for h in pts)
    ch_txt = "; ".join(f"{month_name(pts[i].month)} {'+' if c > 0 else ''}{fmt_num(c)}" for i, c in enumerate(changes, 1))
    overall = pts[-1].units - pts[0].units
    if all(c > 0 for c in changes):
        verdict = "Your consumption has gone UP steadily over the last 3 months"
    elif all(c < 0 for c in changes):
        verdict = "Your consumption has gone DOWN steadily over the last 3 months"
    elif overall > 0:
        verdict = "Overall your consumption went UP over the last 3 months, but not steadily"
    elif overall < 0:
        verdict = "Overall your consumption went DOWN over the last 3 months, but not steadily"
    else:
        verdict = "Your consumption is flat overall across the last 3 months"
    p = pct(overall, abs(pts[0].units)) if pts[0].units else None
    draft = (f"{verdict}: {seq} units (month-to-month changes: {ch_txt}). From {month_name(pts[0].month)} to "
             f"{month_name(pts[-1].month)} the change is {'+' if overall > 0 else ''}{fmt_num(overall)} units"
             + (f" ({'+' if p > 0 else ''}{p}%)." if p is not None and overall != 0 else "."))
    if pts[-1].month == f.bill_month:
        draft += " The latest of these is the current bill month."
    return _res(draft + _net_note(f), {"months": [h.month for h in pts], "units": [str(h.units) for h in pts],
                                       "changes": [str(c) for c in changes], "overall": str(overall)})


# ------------------------------------------------------------------ Q10
def q10_forecast(f: BillFacts) -> dict:
    series = {h.month: h.units for h in f.series_with_current() if h.units is not None}
    if len(series) < 3 or not f.bill_month:
        return _res("The bill does not print enough history (at least 3 months) to make a forecast.",
                    missing=["usage history"])
    target = add_months(max(series), 1)
    fc = forecast(series, target)
    m = fc["methods"]
    parts = [f"{k}: {fmt_num(v)}" for k, v in m.items() if v is not None]
    draft = (f"Estimate: about {_u(fc['point'])} for {month_name(target)}. This is an estimate, calculated as the "
             f"equal-weight average of {len(fc['eligible'])} simple methods using the {fc['n_history']} months printed on the "
             f"bill ({'; '.join(parts)}).")
    if m.get("seasonal naive (same month last year)") is None:
        draft += f" The same month last year ({month_name(add_months(target, -12))}) is not on the bill, so seasonality could only be captured through recent months."
    else:
        draft += " The seasonal method uses the same month last year to account for summer/winter patterns."
    bt = {k: v for k, v in fc["backtest"].items() if v["mae"] is not None}
    if bt:
        best = min(bt.items(), key=lambda kv: kv[1]["mae"])
        draft += (f" In a back-test on this bill's own history the {best[0]} was off by about {fmt_num(best[1]['mae'])} units "
                  f"on average ({best[1]['n']} test months), so treat the figure as a rough guide; actual use depends on weather and appliance use.")
    if f.net_metering:
        draft += " Because this is a net-metered connection, the forecast is for NET units (imports minus solar exports) and may be negative."
    return _res(draft, {k: (str(v) if isinstance(v, Decimal) else v) for k, v in fc.items()},
                assumptions=["equal-weight ensemble", "history printed on the bill only"])


# ------------------------------------------------------------------ Q11
def q11_spread_cost(f: BillFacts) -> dict:
    billed = [(r.month, r.billed) for r in f.payments if r.month and r.billed is not None]
    cur_bill = parse_amount(f.level1.get("current_bill"))
    facts = {"billed": {m: str(v) for m, v in billed}, "current_bill": str(cur_bill) if cur_bill is not None else None}
    if len(billed) >= 6:
        window = billed[-12:]
        total = sum(v for _, v in window)
        avg = q2(total / len(window))
        facts.update({"n": len(window), "total": str(total), "average": str(avg)})
        draft = (f"Set aside about {fmt_pkr(avg)} per month (estimate). This is the average of the {len(window)} monthly bill "
                 f"amounts printed in the bill history ({month_name(window[0][0])} to {month_name(window[-1][0])}), which total "
                 f"{fmt_pkr(total)}.")
        neg = [m for m, v in window if v < 0]
        if neg:
            pos = [v for _, v in window if v > 0]
            draft += (f" {len(neg)} of these months show negative (credit) bill amounts, which pull the average down"
                      + (f"; averaging only the months with a positive bill gives {fmt_pkr(q2(sum(pos) / len(pos)))}." if pos else "."))
            if f.net_metering:
                draft += (" Because this is a net-metered connection, the printed bill amounts appear to include carried-forward "
                          "credit balances, so they are not a clean measure of monthly cost.")
        draft += " These are billed amounts (not payments), and arrears carried into a bill may make some months look higher than the true monthly cost."
        if cur_bill is not None:
            draft += f" For reference, this month's bill is {fmt_pkr(cur_bill)}."
        return _res(draft, facts, assumptions=["billed amounts used as monthly cost"])
    # insufficient billed history: unit-based estimate using this bill's effective rate
    prior = [h for h in f.prior_months(12) if h.units is not None]
    units = f.current_units
    if prior and cur_bill is not None and units:
        rate = cur_bill / units
        avg_units = sum(h.units for h in prior) / len(prior)
        est = q2(avg_units * rate)
        facts.update({"effective_rate": str(q2(rate)), "avg_units": str(q2(avg_units)), "estimate": str(est),
                      "n_units_months": len(prior)})
        draft = (f"Estimate: about {fmt_pkr(est)} per month. The bill prints only {len(billed)} past bill amount(s), not 12, "
                 f"so I estimated the yearly cost from usage instead: your average use over the {len(prior)} months shown "
                 f"is {fmt_num(q2(avg_units), 2)} units, multiplied by this bill's effective cost of {fmt_pkr(q2(rate))} per unit "
                 f"(current bill {fmt_pkr(cur_bill)} / {_u(units)}).")
        if billed:
            avail = q2(sum(v for _, v in billed) / len(billed))
            draft += f" For comparison, the {len(billed)} printed past bill(s) average {fmt_pkr(avail)}."
        draft += (" This assumes the same per-unit cost all year; in reality higher-usage months can cost more per unit "
                  "(slab rates), so keep a margin.")
        if f.net_metering:
            draft += " Net metering credits make the actual payable amounts lower than this cost estimate."
        return _res(draft, facts, assumptions=["constant effective per-unit cost"], missing=["12 months of billed amounts"])
    return _res("The bill does not print enough billing history or usage data to estimate a yearly average cost.",
                facts, missing=["billed history"])


# ------------------------------------------------------------------ Q12
def q12_same_as_last_month(f: BillFacts) -> dict:
    if not f.bill_month:
        return _res("The bill month is not readable, so I cannot identify last month's units.", missing=["bill month"])
    lm = add_months(f.bill_month, -1)
    lu = f.units_for(lm)
    cur_bill = parse_amount(f.level1.get("current_bill"))
    cu = f.current_units
    facts = {"last_month": lm, "last_month_units": str(lu) if lu is not None else None, "current_units": str(cu) if cu is not None else None,
             "current_bill": str(cur_bill) if cur_bill is not None else None}
    if lu is None:
        return _res(f"The bill does not show your units for {month_name(lm)}, so I cannot estimate this.", facts,
                    missing=[f"units for {lm}"])
    if cur_bill is None or not cu:
        prev_bill = next((r.billed for r in f.payments if r.month == lm and r.billed is not None), None)
        msg = (f"I cannot make a reliable estimate. Last month ({month_name(lm)}) shows {_u(lu)}"
               + (" (net units)" if f.net_metering else "") + ". " + _no_units_text(f)
               + " Without a current units figure I cannot scale this month's charges"
               + (f" (current bill {fmt_pkr(cur_bill)})" if cur_bill is not None else "") + ".")
        if prev_bill is not None:
            msg += f" The closest printed reference is last month's own bill amount in the history: {fmt_pkr(prev_bill)}."
            facts["printed_last_month_bill"] = str(prev_bill)
        if f.net_metering:
            msg += " On a net-metered connection the bill also depends on solar exports, which change month to month."
        return _res(msg, facts, missing=["current units"])
    fixed = sum((c["amount"] for c in f.charges if c["type"] in ("fixed", "meter_rent")), D0)
    variable_part = cur_bill - fixed
    est = q2(fixed + variable_part * lu / cu)
    facts.update({"fixed": str(fixed), "estimate": str(est)})
    draft = (f"Estimate: roughly {fmt_pkr(est)}. Last month ({month_name(lm)}) you used {_u(lu)} versus {_u(cu)} this month. "
             f"I took this month's bill of {fmt_pkr(cur_bill)}")
    if fixed:
        draft += f", kept the fixed charges ({fmt_pkr(fixed)}) unchanged and scaled the remaining {fmt_pkr(variable_part)}"
    else:
        draft += ", and scaled it"
    draft += f" by {fmt_num(lu)}/{fmt_num(cu)} units, so taxes and adjustments are assumed proportional to units."
    prev_bill = next((r.billed for r in f.payments if r.month == lm and r.billed is not None), None)
    if prev_bill is not None:
        facts["printed_last_month_bill"] = str(prev_bill)
        draft += f" For comparison, the bill history shows {month_name(lm)}'s actual bill was {fmt_pkr(prev_bill)}."
    draft += (" This excludes arrears/previous dues and assumes this month's rates; slab boundaries, FPA and "
              "quarterly adjustments change month to month, so the real bill may differ.")
    if f.net_metering:
        draft += (" Because this is a net-metered connection, the actual payable also depends on solar export credits, "
                  "which this simple estimate does not model.")
    return _res(draft, facts, assumptions=["same rates as current bill", "fixed charges constant",
                                           "other charges proportional to units", "arrears excluded"])


# ------------------------------------------------------------------ helpers for chat
def tax_share(f: BillFacts) -> dict:
    tt = parse_amount(f.level1.get("total_taxes"))
    cb = parse_amount(f.level1.get("current_bill"))
    if tt is None or not cb:
        return _res("The bill does not print a tax total and current bill I can compare.", missing=["total_taxes"])
    p = pct(tt, cb)
    lines = "; ".join(f"{t['label']} {fmt_pkr(t['amount'])}" for t in f.taxes)
    d = f"Taxes and duties total {fmt_pkr(tt)} out of your current bill of {fmt_pkr(cb)}, about {p}%."
    if lines:
        d += f" The tax lines are: {lines}."
    return _res(d, {"total_taxes": str(tt), "current_bill": str(cb), "percent": str(p)})


def months_above(f: BillFacts, threshold: Decimal) -> dict:
    prior = [h for h in f.prior_months(12) if h.units is not None]
    above = [h for h in prior if h.units > threshold]
    d = (f"{len(above)} of the {len(prior)} previous months exceeded {fmt_num(threshold)} units"
         + (": " + ", ".join(f"{month_name(h.month)} ({fmt_num(h.units)})" for h in above) if above else "") + ".")
    if f.current_units is not None:
        inc = f.current_units > threshold
        d += (f" The current month used {_u(f.current_units)}, so the count is {len(above) + (1 if inc else 0)} if you include it."
              if inc else f" The current month used {_u(f.current_units)}, so the count is {len(above)} whether or not the current month is included.")
    return _res(d, {"threshold": str(threshold), "count": len(above), "months": [h.month for h in above]})


QUESTION_TOOLS = {
    "Q1": q1_net_metering, "Q2": q2_highest_month, "Q3": q3_fpa, "Q4": q4_late_surcharge,
    "Q5": q5_same_month_last_year, "Q6": q6_average, "Q7": q7_summer_winter, "Q8": q8_payments,
    "Q9": q9_last3, "Q10": q10_forecast, "Q11": q11_spread_cost, "Q12": q12_same_as_last_month,
}

_ROUND = ROUND_HALF_UP  # re-export for tests
