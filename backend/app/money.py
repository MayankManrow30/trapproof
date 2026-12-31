"""Exact integer minor-unit (paise) and Decimal money parsing & formatting.

Never uses binary floating point for monetary arithmetic.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Optional

_CURRENCY_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(?:₹|\bINR\b|\bRs\.?\s*)", re.IGNORECASE), "INR"),
    (re.compile(r"(?:\bUSD\b|\$)"), "USD"),
    (re.compile(r"(?:\bEUR\b|€)"), "EUR"),
    (re.compile(r"(?:\bGBP\b|£)"), "GBP"),
]

_UNKNOWN_SYMBOL_RE = re.compile(r"[¤¥₩₽฿₫₪₴₦₱]")
_NUMBER_RE = re.compile(r"([+-]?\s*\d[\d,]*(?:\.\d{1,2})?)")


@dataclass(frozen=True)
class ParsedMoney:
    minor: int
    currency: str
    raw: str
    is_free: bool = False


class MoneyParseError(ValueError):
    """Raised when a price string cannot be safely parsed into minor units."""


def detect_currency(text: str) -> Optional[str]:
    if not text:
        return None
    if _UNKNOWN_SYMBOL_RE.search(text):
        return "UNKNOWN"
    for pattern, code in _CURRENCY_PATTERNS:
        if pattern.search(text):
            return code
    return None


def parse_money_to_minor(raw: str, default_currency: Optional[str] = "INR") -> ParsedMoney:
    """Parse human-readable currency text (e.g. '₹1,23,456.75', 'Rs. 999', 'Free') to integer minor units."""
    if raw is None:
        raise MoneyParseError("Empty price value")
    cleaned = raw.strip()
    if not cleaned:
        raise MoneyParseError("Empty price value")

    lowered = cleaned.lower()
    if lowered in {"free", "₹0", "inr 0", "rs. 0", "rs 0", "0", "0.00", "nil", "included"}:
        curr = detect_currency(cleaned) or default_currency or "UNKNOWN"
        if curr == "UNKNOWN":
            raise MoneyParseError(f"Unknown currency in '{cleaned}'")
        return ParsedMoney(minor=0, currency=curr, raw=cleaned, is_free=(lowered in {"free", "nil"}))

    detected = detect_currency(cleaned)
    if detected == "UNKNOWN":
        raise MoneyParseError(f"Unsupported/unknown currency symbol in '{cleaned}'")
    currency = detected or default_currency
    if not currency or currency == "UNKNOWN":
        raise MoneyParseError(f"Missing currency in '{cleaned}'")

    # Handle trailing minus/plus signs or prefixed signs safely
    negative = "-" in cleaned and not re.search(r"[a-zA-Z]-\d", cleaned)
    # Remove known currency labels before extracting number
    stripped = cleaned
    for pat, _ in _CURRENCY_PATTERNS:
        stripped = pat.sub("", stripped)
    stripped = stripped.replace("\u00a0", " ").replace(" ", "")
    match = _NUMBER_RE.search(stripped)
    if not match:
        raise MoneyParseError(f"No numeric amount found in '{cleaned}'")

    num_str = match.group(1).replace(",", "").replace(" ", "")
    if negative and not num_str.startswith("-"):
        num_str = "-" + num_str.lstrip("+")

    try:
        dec = Decimal(num_str)
    except InvalidOperation as exc:
        raise MoneyParseError(f"Invalid decimal '{num_str}' from '{cleaned}'") from exc

    minor_dec = (dec * Decimal(100)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return ParsedMoney(minor=int(minor_dec), currency=currency, raw=cleaned)


def format_minor_inr(minor: int, currency: str = "INR") -> str:
    """Format integer minor units using Indian grouping for INR."""
    sign = "-" if minor < 0 else ""
    abs_minor = abs(minor)
    rupees, paise = divmod(abs_minor, 100)
    if currency == "INR":
        s = str(rupees)
        if len(s) > 3:
            last3 = s[-3:]
            rest = s[:-3]
            groups = []
            while len(rest) > 2:
                groups.insert(0, rest[-2:])
                rest = rest[:-2]
            if rest:
                groups.insert(0, rest)
            formatted_int = ",".join(groups) + "," + last3
        else:
            formatted_int = s
        if paise == 0:
            return f"{sign}₹{formatted_int}"
        return f"{sign}₹{formatted_int}.{paise:02d}"
    return f"{sign}{currency} {rupees:,}.{paise:02d}"


def percent_of_baseline(numerator_minor: int, denominator_minor: int) -> Optional[Decimal]:
    """Compute percentage (numerator / denominator * 100) rounded to 1 decimal place using Decimal."""
    if denominator_minor <= 0:
        return None
    pct = (Decimal(numerator_minor) * Decimal(100)) / Decimal(denominator_minor)
    return pct.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
