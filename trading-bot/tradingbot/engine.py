"""One decision step, shared by the backtester and (later) the live runner.

Decisions are made on completed bars and executed at the next available price,
so the backtest never uses information it would not have had.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from .broker import Broker
from .models import Bar
from .risk import RiskManager
from .strategy import TrendStrategy


@dataclass
class Journal:
    """Append-only record of every decision; this is what a daily review reads."""
    entries: list[dict] = field(default_factory=list)
    path: str | None = None

    def log(self, **entry) -> None:
        self.entries.append(entry)
        if self.path:
            with open(self.path, "a") as f:
                f.write(json.dumps(entry) + "\n")


def decide(history: dict[str, list[Bar]], held: set[str], strategy: TrendStrategy) -> dict[str, bool]:
    """Target state per symbol: True = want long, False = want flat."""
    return {s: strategy.wants_long(bars, s in held) for s, bars in history.items() if bars}


def execute(day: str, targets: dict[str, bool], prices: dict[str, float], broker: Broker,
            risk: RiskManager, journal: Journal) -> None:
    positions = broker.positions()
    equity = broker.equity(prices)
    risk.start_day(day, equity)
    risk.check_equity(equity)

    # Symbols missing from targets (e.g. not trading today) are left alone unless the kill switch is on.
    to_close = [s for s in positions if risk.halted or targets.get(s) is False]
    for s in to_close:
        ok, reason = risk.can_close()
        if not ok:
            journal.log(day=day, action="close_blocked", symbol=s, reason=reason)
            continue
        fill = broker.close(s, prices[s])
        risk.record_trade()
        journal.log(day=day, action="close", symbol=s, units=fill.units, price=fill.price, cost=fill.cost,
                    reason="halted" if risk.halted else "signal_exit")

    wanted = [s for s, want in targets.items() if want and s not in broker.positions()]
    for s in wanted:
        positions = broker.positions()
        equity = broker.equity(prices)
        gross = sum(p.value(prices[sym]) for sym, p in positions.items())
        target_usd = equity * risk.limits.max_position_pct
        amount, reason = risk.size_open(s, target_usd, equity, gross, 0.0, broker.cash())
        if amount <= 0:
            journal.log(day=day, action="open_blocked", symbol=s, reason=reason)
            continue
        fill = broker.open_long(s, amount, prices[s])
        risk.record_trade()
        journal.log(day=day, action="open", symbol=s, usd=round(amount, 2), units=fill.units,
                    price=fill.price, cost=fill.cost)
