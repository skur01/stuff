from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Bar:
    date: str
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0


@dataclass
class Position:
    symbol: str
    units: float
    entry_price: float

    def value(self, price: float) -> float:
        return self.units * price


@dataclass(frozen=True)
class Fill:
    symbol: str
    side: str  # "buy" or "sell"
    units: float
    price: float  # price actually paid/received, after spread
    cost: float  # spread + fees paid on this fill, in USD
