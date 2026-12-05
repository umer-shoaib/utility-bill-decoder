"""Deterministic parsing of printed bill text into typed values.

Models transcribe *printed text*; this module turns it into numbers/dates so that sign rules
(CR = credit = negative), comma stripping and printed precision are applied identically everywhere.
"""
from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
_FULL = {"january": 1, "february": 2, "march": 3, "april": 4, "june": 6, "july": 7, "august": 8,
         "september": 9, "sept": 9, "october": 10, "november": 11, "december": 12}

_NUM_RE = re.compile(r"[-+−–]?\s*\d[\d,]*(?:\.\d+)?|[-+−–]?\s*\.\d+")
_NON_VALUE = re.compile(r"not\s*to\s*be\s*paid|n/?a\b|nil\b|^-+$|^—+$", re.I)


def parse_amount(text: str | int | float | Decimal | None) -> Decimal | None:
    """Parse a printed amount. Returns None for blank/non-numeric text.

    Rules: strip currency labels (Rs., PKR) and thousands separators; a trailing/leading 'CR'
    (credit) makes the value negative; a leading minus is kept; parentheses mean negative;
    printed decimal places are preserved (Decimal keeps '1,054.00' as 1054.00).
    """
    if text is None:
        return None
    if isinstance(text, Decimal):
        return text
    if isinstance(text, (int, float)):
        return Decimal(str(text))
    t = str(text).strip()
    if not t or _NON_VALUE.search(t):
        return None
    credit = bool(re.search(r"\bCR\b|\dCR\b|CR$", t, re.I))
    paren = bool(re.match(r"^\(.*\)$", t))
    t2 = re.sub(r"(?i)rs\.?|pkr|/-|\bcr\b", " ", t)
    t2 = re.sub(r"(?i)(\d)cr\b", r"\1", t2)
    m = _NUM_RE.search(t2)
    if not m:
        return None
    raw = m.group(0).replace(" ", "").replace(",", "").replace("−", "-").replace("–", "-")
    try:
        val = Decimal(raw)
    except InvalidOperation:
        return None
    if (credit or paren) and val > 0:
        val = -val
    return val


def has_secondary_number(text: str | None) -> bool:
    """True if a printed cell holds more than one number (e.g. '39411 / 2') — flagged as ambiguous."""
    if not text:
        return False
    return len(_NUM_RE.findall(re.sub(r"(?i)rs\.?", "", str(text)))) > 1


def _year(y: str) -> int:
    v = int(y)
    return 2000 + v if v < 100 else v


def _month(tok: str) -> int | None:
    tok = tok.strip().lower().rstrip(".")
    if tok in _FULL:
        return _FULL[tok]
    return MONTHS.get(tok[:3]) if tok[:3] in MONTHS else None


def parse_date(text: str | None) -> str | None:
    """Parse printed dates to YYYY-MM-DD. Accepts '07-Apr-2026', '21st Apr 2026', '25 SEP 26',
    '03-Apr-26', '2026-04-21', '21/04/2026' (day-first, Pakistani convention)."""
    if not text:
        return None
    t = str(text).strip()
    m = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", t)
    if m:
        return _iso(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    m = re.search(r"(\d{1,2})(?:st|nd|rd|th)?[\s\-/.,]+([A-Za-z]{3,9})[\s\-/.,']+(\d{2,4})", t)
    if m and _month(m.group(2)):
        return _iso(_year(m.group(3)), _month(m.group(2)), int(m.group(1)))
    m = re.search(r"([A-Za-z]{3,9})[\s\-/.]+(\d{1,2})(?:st|nd|rd|th)?,?[\s\-/.]+(\d{4})", t)
    if m and _month(m.group(1)):
        return _iso(int(m.group(3)), _month(m.group(1)), int(m.group(2)))
    m = re.search(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2,4})", t)
    if m:
        return _iso(_year(m.group(3)), int(m.group(2)), int(m.group(1)))
    return None


def parse_month(text: str | None) -> str | None:
    """Parse a billing month to YYYY-MM: 'Apr-26', 'SEP 26', 'JUL 2026', '2026-07', '04/26'."""
    if not text:
        return None
    t = str(text).strip()
    m = re.fullmatch(r"\s*(\d{4})-(\d{1,2})(?:-\d{1,2})?\s*", t)
    if m and 1 <= int(m.group(2)) <= 12:
        return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}"
    m = re.search(r"([A-Za-z]{3,9})[\s\-/.,']+(\d{2,4})\b", t)
    if m and _month(m.group(1)):
        return f"{_year(m.group(2)):04d}-{_month(m.group(1)):02d}"
    m = re.fullmatch(r"\s*(\d{1,2})\s*/\s*(\d{2,4})\s*", t)
    if m and 1 <= int(m.group(1)) <= 12:
        return f"{_year(m.group(2)):04d}-{int(m.group(1)):02d}"
    return None


def _iso(y: int, mo: int | None, d: int) -> str | None:
    if not mo:
        return None
    try:
        return date(y, mo, d).isoformat()
    except ValueError:
        return None
