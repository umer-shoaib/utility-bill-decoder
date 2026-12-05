"""Transparent next-month consumption forecast (M10).

Methods: 3-month moving average, weighted average (0.2/0.3/0.5, newest heaviest), seasonal naive
(same calendar month one year earlier, only if printed). Ensemble = equal-weight mean of eligible
methods (we do not tune weights: the per-bill history is far too short to justify it). A rolling-origin
backtest (no future leakage) reports each method's MAE and sample size for transparency only.
No confidence intervals are produced. Net units (net metering) are forecast as net units.
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

W = (Decimal("0.2"), Decimal("0.3"), Decimal("0.5"))


def _r(d: Decimal) -> Decimal:
    return d.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def moving_average(vals: list[Decimal]) -> Decimal | None:
    return sum(vals[-3:]) / 3 if len(vals) >= 3 else None


def weighted_average(vals: list[Decimal]) -> Decimal | None:
    if len(vals) < 3:
        return None
    return sum(w * v for w, v in zip(W, vals[-3:]))


def seasonal_naive(series: dict[str, Decimal], target_month: str) -> Decimal | None:
    y, m = int(target_month[:4]), int(target_month[5:7])
    return series.get(f"{y - 1:04d}-{m:02d}")


def forecast(series: dict[str, Decimal], target_month: str) -> dict:
    """series: {YYYY-MM: units} chronological history up to and including the latest known month."""
    months = sorted(series)
    vals = [series[m] for m in months]
    methods = {"3-month moving average": moving_average(vals), "weighted average (0.2/0.3/0.5)": weighted_average(vals),
               "seasonal naive (same month last year)": seasonal_naive(series, target_month)}
    eligible = {k: v for k, v in methods.items() if v is not None}
    point = sum(eligible.values()) / len(eligible) if eligible else None
    # rolling-origin backtest: predict month i from months < i only
    errs: dict[str, list[Decimal]] = {k: [] for k in methods}
    for i in range(3, len(months)):
        past = {m: series[m] for m in months[:i]}
        pv = [series[m] for m in months[:i]]
        actual = series[months[i]]
        for k, fn in (("3-month moving average", lambda: moving_average(pv)),
                      ("weighted average (0.2/0.3/0.5)", lambda: weighted_average(pv)),
                      ("seasonal naive (same month last year)", lambda: seasonal_naive(past, months[i]))):
            p = fn()
            if p is not None:
                errs[k].append(abs(p - actual))
    backtest = {k: {"mae": _r(sum(v) / len(v)) if v else None, "n": len(v)} for k, v in errs.items()}
    return {"target_month": target_month, "point": _r(point) if point is not None else None,
            "methods": {k: (_r(v) if v is not None else None) for k, v in methods.items()},
            "eligible": list(eligible), "backtest": backtest, "n_history": len(vals)}
