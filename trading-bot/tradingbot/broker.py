"""Broker interface plus a local paper broker that charges realistic costs."""
from __future__ import annotations

from typing import Protocol

from .models import Fill, Position


class Broker(Protocol):
    def cash(self) -> float: ...
    def positions(self) -> dict[str, Position]: ...
    def equity(self, prices: dict[str, float]) -> float: ...
    def open_long(self, symbol: str, amount_usd: float, price: float) -> Fill: ...
    def close(self, symbol: str, price: float) -> Fill: ...


class PaperBroker:
    """Simulated account. Long-only, no leverage.

    cost_bps_per_side models half the bid/ask spread (you buy above mid, sell below).
    fee_per_trade is a flat USD fee per fill. Set both to match your real account.
    """

    def __init__(self, starting_cash: float, cost_bps_per_side: float = 5.0, fee_per_trade: float = 0.0):
        self._cash = starting_cash
        self._positions: dict[str, Position] = {}
        self.cost_rate = cost_bps_per_side / 10_000
        self.fee_per_trade = fee_per_trade
        self.total_costs = 0.0
        self.fills: list[Fill] = []

    def cash(self) -> float:
        return self._cash

    def positions(self) -> dict[str, Position]:
        return dict(self._positions)

    def equity(self, prices: dict[str, float]) -> float:
        return self._cash + sum(p.value(prices[s]) for s, p in self._positions.items())

    def open_long(self, symbol: str, amount_usd: float, price: float) -> Fill:
        if amount_usd <= 0:
            raise ValueError("amount must be positive")
        if amount_usd + self.fee_per_trade > self._cash + 1e-9:
            raise ValueError(f"insufficient cash for {symbol}: need {amount_usd:.2f}, have {self._cash:.2f}")
        paid = price * (1 + self.cost_rate)
        units = amount_usd / paid
        cost = units * (paid - price) + self.fee_per_trade
        self._cash -= amount_usd + self.fee_per_trade
        if symbol in self._positions:
            old = self._positions[symbol]
            total = old.units + units
            old.entry_price = (old.units * old.entry_price + units * paid) / total
            old.units = total
        else:
            self._positions[symbol] = Position(symbol, units, paid)
        return self._record(Fill(symbol, "buy", units, paid, cost))

    def close(self, symbol: str, price: float) -> Fill:
        pos = self._positions.pop(symbol)
        received = price * (1 - self.cost_rate)
        cost = pos.units * (price - received) + self.fee_per_trade
        self._cash += pos.units * received - self.fee_per_trade
        return self._record(Fill(symbol, "sell", pos.units, received, cost))

    def _record(self, fill: Fill) -> Fill:
        self.total_costs += fill.cost
        self.fills.append(fill)
        return fill
