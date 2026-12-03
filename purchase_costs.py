"""Estimate standard residential stamp duty from VAT-exclusive consideration."""

from decimal import Decimal, ROUND_HALF_UP
from math import isfinite

from assumptions import STAMP_DUTY_BANDS


def estimate_stamp_duty(
    consideration: float,
    bands: tuple[tuple[int | None, float], ...] = STAMP_DUTY_BANDS,
) -> float:
    if not isfinite(consideration) or not 0 <= consideration <= 100_000_000:
        raise ValueError("Stamp duty consideration must be between €0 and €100,000,000.")
    if not bands or bands[-1][0] is not None:
        raise ValueError("Stamp duty bands must end with an open upper limit.")
    taxable = Decimal(str(consideration))
    lower = Decimal(0)
    duty = Decimal(0)
    for index, (upper_bound, rate) in enumerate(bands):
        if not isfinite(rate) or not 0 <= rate <= 100:
            raise ValueError("Stamp duty rates must be between 0 and 100 percent.")
        if upper_bound is None:
            if index != len(bands) - 1:
                raise ValueError("Only the final stamp duty band may be open-ended.")
            upper = max(taxable, lower)
        else:
            upper = Decimal(upper_bound)
            if upper <= lower:
                raise ValueError("Stamp duty band limits must increase.")
        portion = max(Decimal(0), min(taxable, upper) - lower)
        duty += portion * Decimal(str(rate)) / 100
        lower = upper
    return float(duty.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
