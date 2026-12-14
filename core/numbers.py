"""Locale-tolerant decimal parsing: both "12,5" and "12.5" are accepted."""

import re
from decimal import Decimal

DECIMAL_PATTERN = re.compile(r"^(\d+)(?:[.,](\d+))?$")


class DecimalParseError(ValueError):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def parse_decimal(raw, max_decimals: int = 2) -> Decimal:
    """Parse ``raw`` (str, int, Decimal) into a non-negative Decimal.

    Raises :class:`DecimalParseError` with code ``invalid`` or ``too_many_decimals``.
    """
    if isinstance(raw, Decimal):
        text = format(raw, "f")
    else:
        text = str(raw if raw is not None else "").strip().replace(" ", "")
    match = DECIMAL_PATTERN.match(text)
    if not match:
        raise DecimalParseError("invalid")
    integer, fraction = match.group(1), match.group(2) or ""
    if len(fraction.rstrip("0")) > max_decimals:
        raise DecimalParseError("too_many_decimals")
    return Decimal(f"{integer}.{fraction or '0'}")
