"""Simple trend-following rule on daily bars.

Enter long when the close is above both the slow and the fast moving average.
Exit when the close drops below the fast moving average.
Deliberately simple: few parameters means less room to overfit history.
"""
from __future__ import annotations

from dataclasses import dataclass

from .models import Bar


def sma(values: list[float], n: int) -> float | None:
    if len(values) < n:
        return None
    return sum(values[-n:]) / n


@dataclass(frozen=True)
class TrendStrategy:
    fast: int = 20
    slow: int = 100

    def wants_long(self, bars: list[Bar], currently_long: bool) -> bool:
        closes = [b.close for b in bars]
        fast, slow = sma(closes, self.fast), sma(closes, self.slow)
        if fast is None or slow is None:
            return False
        last = closes[-1]
        if currently_long:
            return last >= fast
        return last > fast and last > slow
