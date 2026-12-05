"""Official Level 1 output schema (participant guide section 5). Exact keys, no extras."""
from __future__ import annotations

import json
import re
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator

ChargeType = Literal["energy", "fixed", "fpa", "quarterly_adjustment", "surcharge", "meter_rent", "subsidy", "other"]
TaxType = Literal["gst", "electricity_duty", "income_tax", "municipal_tax", "other_tax"]

LEVEL1_KEYS = [
    "provider", "tariff", "sanctioned_load_kw", "bill_month", "reading_date", "issue_date", "due_date",
    "previous_reading", "current_reading", "units_consumed", "charges", "total_charges", "taxes",
    "total_taxes", "current_bill", "arrears", "payable_within_due_date", "payable_after_due_date",
]


class ChargeItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: ChargeType
    amount: Decimal


class TaxItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: TaxType
    amount: Decimal


class Level1(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: Literal["KE", "LESCO", "IESCO"] | None
    tariff: str | None
    sanctioned_load_kw: Decimal | None
    bill_month: str | None
    reading_date: str | None
    issue_date: str | None
    due_date: str | None
    previous_reading: Decimal | None
    current_reading: Decimal | None
    units_consumed: Decimal | None
    charges: list[ChargeItem]
    total_charges: Decimal | None
    taxes: list[TaxItem]
    total_taxes: Decimal | None
    current_bill: Decimal | None
    arrears: Decimal | None
    payable_within_due_date: Decimal | None
    payable_after_due_date: Decimal | None

    @field_validator("bill_month")
    @classmethod
    def _month(cls, v):
        if v is not None and not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", v):
            raise ValueError(f"bill_month must be YYYY-MM, got {v!r}")
        return v

    @field_validator("reading_date", "issue_date", "due_date")
    @classmethod
    def _date(cls, v):
        if v is not None and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
            raise ValueError(f"date must be YYYY-MM-DD, got {v!r}")
        return v

    def to_json_obj(self) -> dict:
        d = self.model_dump()
        return {k: d[k] for k in LEVEL1_KEYS}

    def to_json_line(self) -> str:
        return dumps_decimal(self.to_json_obj())


class _RawNumber(float):
    """Float subclass whose repr is the printed decimal text, so json.dumps writes e.g. 1054.00."""

    def __new__(cls, d: Decimal):
        obj = super().__new__(cls, float(d))
        obj._text = format(d, "f")
        return obj

    def __repr__(self):
        return self._text


def _convert(o):
    if isinstance(o, Decimal):
        if o == o.to_integral_value() and "." not in format(o, "f"):
            return int(o)
        return _RawNumber(o)
    if isinstance(o, dict):
        return {k: _convert(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_convert(v) for v in o]
    return o


class _Enc(json.JSONEncoder):
    def iterencode(self, o, _one_shot=False):
        return super().iterencode(_convert(o), _one_shot)


def dumps_decimal(obj) -> str:
    """One-line JSON; Decimals become JSON numbers with printed precision (never quoted)."""
    # float.__repr__ is used by the C encoder; use the pure-python encoder so _RawNumber.__repr__ applies.
    enc = json.JSONEncoder(ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    enc.c_make_encoder = None  # type: ignore[attr-defined]
    return "".join(json.encoder._make_iterencode(  # type: ignore[attr-defined]
        {}, enc.default, json.encoder.py_encode_basestring, enc.indent, repr, enc.key_separator,
        enc.item_separator, enc.sort_keys, enc.skipkeys, True)(_convert(obj), 0))
