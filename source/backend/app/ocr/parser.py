"""Turn OCR tokens into searchable evidence: numeric index, text search, line grouping, anchors."""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from app.ocr.paddle import OCRToken

_NUM = re.compile(r"-?\d[\d,]*(?:\.\d+)?")
# identifiers we never want to surface from OCR text (long digit runs, CNIC-like, phone-like)
_IDENT = re.compile(r"\b\d{5}-\d{7}-\d\b|\b\d{10,}\b|\b\d{4}-\d{7}\b")


def _numbers(text: str) -> list[Decimal]:
    out = []
    credit = bool(re.search(r"CR\b", text, re.I))
    for m in _NUM.findall(text):
        try:
            d = Decimal(m.replace(",", ""))
        except InvalidOperation:
            continue
        out.append(-abs(d) if credit else d)
    return out


@dataclass
class OCRIndex:
    tokens: list[OCRToken]
    numbers: dict[Decimal, list[int]] = field(default_factory=lambda: defaultdict(list))
    text_lower: str = ""

    @classmethod
    def build(cls, tokens: list[OCRToken]) -> "OCRIndex":
        idx = cls(tokens=tokens)
        for i, t in enumerate(tokens):
            for n in _numbers(t.text):
                idx.numbers[n.normalize()].append(i)
        idx.text_lower = " | ".join(t.text.lower() for t in tokens)
        return idx

    def supports_number(self, value: Decimal | None) -> str:
        """'exact' if the signed value is printed, 'abs' if only the magnitude is, '' if absent."""
        if value is None:
            return ""
        v = Decimal(value).normalize()
        if v in self.numbers:
            return "exact"
        if (-v).normalize() in self.numbers:
            return "abs"
        return ""

    def supports_text(self, s: str | None) -> bool:
        if not s:
            return False
        norm = re.sub(r"\s+", "", s.lower())
        return norm in re.sub(r"\s+", "", self.text_lower)

    def find_anchor(self, patterns: list[str]) -> OCRToken | None:
        for p in patterns:
            rx = re.compile(p, re.I)
            for t in self.tokens:
                if rx.search(t.text):
                    return t
        return None

    def redacted_text(self, max_chars: int = 6000) -> str:
        """OCR text with identifier-like digit runs masked (for prompts/logs)."""
        return _IDENT.sub("[ID]", " | ".join(t.text for t in self.tokens))[:max_chars]
