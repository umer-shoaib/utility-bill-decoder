"""Typed, bill-only facts derived from the canonical extraction (input to all reasoning tools)."""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from app.extraction.normalizer import charge_and_tax_lines
from app.extraction.parsing import parse_amount, parse_date, parse_month

MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
               "November", "December"]


def month_name(ym: str) -> str:
    y, m = int(ym[:4]), int(ym[5:7])
    return f"{MONTH_NAMES[m - 1]} {y}"


def add_months(ym: str, k: int) -> str:
    y, m = int(ym[:4]), int(ym[5:7])
    t = y * 12 + (m - 1) + k
    return f"{t // 12:04d}-{t % 12 + 1:02d}"


def q2(d: Decimal) -> Decimal:
    return d.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def fmt_num(d: Decimal | int | float | None, places: int | None = None) -> str:
    if d is None:
        return "n/a"
    d = Decimal(str(d))
    if places is not None:
        d = d.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    if d == d.to_integral_value() and places in (None, 0):
        return f"{int(d):,}"
    s = f"{d:,.{places if places is not None else max(0, -d.as_tuple().exponent)}f}"
    return s


def fmt_pkr(d: Decimal | None, places: int = 2) -> str:
    if d is None:
        return "n/a"
    d = Decimal(str(d))
    if d.as_tuple().exponent >= 0:  # printed/derived as a whole number: keep it whole
        return f"PKR {fmt_num(d)}"
    return f"PKR {fmt_num(d, places)}"


def pct(a: Decimal, b: Decimal) -> Decimal | None:
    if b is None or b == 0 or a is None:
        return None
    return (a / b * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


@dataclass
class HistoryPoint:
    month: str
    units: Decimal | None
    printed_month: str | None = None


@dataclass
class PaymentRow:
    month: str | None
    billed: Decimal | None
    payment: Decimal | None
    pay_date: str | None


@dataclass
class BillFacts:
    bill_id: str
    level1: dict
    raw: dict
    classification: dict
    provider: str | None
    bill_month: str | None
    current_units: Decimal | None
    history: list[HistoryPoint] = field(default_factory=list)      # chronological, may include current month
    payments: list[PaymentRow] = field(default_factory=list)       # chronological
    charges: list[dict] = field(default_factory=list)
    taxes: list[dict] = field(default_factory=list)

    @property
    def net_metering(self) -> bool:
        return bool(self.classification.get("net_metering"))

    def units_for(self, ym: str) -> Decimal | None:
        for h in self.history:
            if h.month == ym:
                return h.units
        if ym == self.bill_month:
            return self.current_units
        return None

    def prior_months(self, n: int = 12) -> list[HistoryPoint]:
        """Up to n history months strictly before the bill month (chronological)."""
        if not self.bill_month:
            pts = [h for h in self.history]
            return pts[-n:]
        pts = [h for h in self.history if h.month < self.bill_month]
        return pts[-n:]

    def current_in_history(self) -> bool:
        return any(h.month == self.bill_month for h in self.history)

    def series_with_current(self) -> list[HistoryPoint]:
        pts = [h for h in self.history if not self.bill_month or h.month <= self.bill_month]
        if self.bill_month and not self.current_in_history() and self.current_units is not None:
            pts.append(HistoryPoint(self.bill_month, self.current_units, "current bill"))
        return pts


def build_facts(bill_id: str, level1: dict, raw: dict, classification: dict) -> BillFacts:
    from decimal import Decimal as D

    def dec(v):
        return None if v is None else D(str(v))

    hist: dict[str, HistoryPoint] = {}
    for h in raw.get("usage_history") or []:
        m = parse_month(h.get("month")) or parse_month(h.get("printed_month"))
        if m:
            hist[m] = HistoryPoint(m, parse_amount(h.get("units")), h.get("printed_month"))
    pays = []
    for p in raw.get("payment_history") or []:
        pays.append(PaymentRow(parse_month(p.get("month")), parse_amount(p.get("billed_amount")),
                               parse_amount(p.get("payment")), parse_date(p.get("pay_date")) or p.get("pay_date")))
    pays.sort(key=lambda r: r.month or "")
    charges, taxes = charge_and_tax_lines(raw)
    return BillFacts(
        bill_id=bill_id, level1=level1, raw=raw, classification=classification or {},
        provider=level1.get("provider"), bill_month=level1.get("bill_month"),
        current_units=dec(level1.get("units_consumed")),
        history=[hist[k] for k in sorted(hist)], payments=pays, charges=charges, taxes=taxes)
