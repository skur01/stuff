"""Backtest the strategy on daily CSV data, with costs, against buy-and-hold.

CSV format: one file per symbol named <SYMBOL>.csv with a header containing
Date, Open, High, Low, Close (Volume optional). Yahoo/Stooq exports work as-is.

Usage: python -m tradingbot.backtest --data path/to/csvs [--cash 10000] [--cost-bps 5]
"""
from __future__ import annotations

import argparse
import csv
import math
import os
from dataclasses import dataclass

from .broker import PaperBroker
from .engine import Journal, decide, execute
from .models import Bar
from .risk import RiskLimits, RiskManager
from .strategy import TrendStrategy


def load_csv(path: str) -> list[Bar]:
    bars = []
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            r = {k.strip().lower(): v for k, v in row.items()}
            try:
                bars.append(Bar(r["date"], float(r["open"]), float(r["high"]), float(r["low"]),
                                float(r["close"]), float(r.get("volume") or 0)))
            except (ValueError, KeyError):
                continue  # skip malformed or null rows
    bars.sort(key=lambda b: b.date)
    return bars


def load_dir(path: str) -> dict[str, list[Bar]]:
    return {os.path.splitext(n)[0].upper(): load_csv(os.path.join(path, n))
            for n in sorted(os.listdir(path)) if n.lower().endswith(".csv")}


@dataclass
class Result:
    equity_curve: list[tuple[str, float]]
    benchmark_curve: list[tuple[str, float]]
    fills: int
    total_costs: float
    exposure: float  # average share of equity invested
    journal: Journal

    @staticmethod
    def _stats(curve: list[tuple[str, float]]) -> dict[str, float]:
        start, end = curve[0][1], curve[-1][1]
        years = max(len(curve) - 1, 1) / 252
        peak, mdd = start, 0.0
        for _, v in curve:
            peak = max(peak, v)
            mdd = min(mdd, v / peak - 1)
        return {"total_return": end / start - 1, "cagr": (end / start) ** (1 / years) - 1, "max_drawdown": mdd}

    def summary(self) -> str:
        s, b = self._stats(self.equity_curve), self._stats(self.benchmark_curve)
        pct = lambda x: f"{x * 100:7.2f}%"
        return "\n".join([
            f"Period: {self.equity_curve[0][0]} -> {self.equity_curve[-1][0]} ({len(self.equity_curve)} days)",
            f"{'':16}{'strategy':>10}{'buy&hold':>10}",
            f"{'total return':16}{pct(s['total_return']):>10}{pct(b['total_return']):>10}",
            f"{'CAGR':16}{pct(s['cagr']):>10}{pct(b['cagr']):>10}",
            f"{'max drawdown':16}{pct(s['max_drawdown']):>10}{pct(b['max_drawdown']):>10}",
            f"Trades (fills): {self.fills}   costs paid: ${self.total_costs:,.2f}   avg invested: {self.exposure * 100:.0f}%",
        ])


def run(data: dict[str, list[Bar]], cash: float = 10_000, cost_bps: float = 5.0, fee: float = 0.0,
        strategy: TrendStrategy | None = None, limits: RiskLimits | None = None) -> Result:
    strategy = strategy or TrendStrategy()
    broker = PaperBroker(cash, cost_bps, fee)
    risk = RiskManager(limits or RiskLimits())
    journal = Journal()
    by_date = {s: {b.date: b for b in bars} for s, bars in data.items()}
    dates = sorted({d for bars in by_date.values() for d in bars})

    history: dict[str, list[Bar]] = {s: [] for s in data}
    last_close: dict[str, float] = {}
    pending: dict[str, bool] | None = None
    curve, exposure_sum = [], 0.0

    # Benchmark: equal-weight buy-and-hold of every symbol, bought at its first open, same costs.
    bench = PaperBroker(cash, cost_bps, fee)
    bench_bought: set[str] = set()

    bench_curve = []
    for d in dates:
        today = {s: by_date[s][d] for s in data if d in by_date[s]}
        open_px = {**last_close, **{s: b.open for s, b in today.items()}}
        if pending is not None:
            tradable = {s: v for s, v in pending.items() if s in today}  # only trade symbols open today
            execute(d, tradable, open_px, broker, risk, journal)
        for s, b in today.items():
            if s not in bench_bought:
                bench.open_long(s, min(cash / len(data), bench.cash()), b.open)
                bench_bought.add(s)
            history[s].append(b)
            last_close[s] = b.close
        eq = broker.equity(last_close)
        invested = eq - broker.cash()
        exposure_sum += invested / eq if eq else 0
        curve.append((d, eq))
        bench_curve.append((d, bench.equity(last_close)))
        pending = decide(history, set(broker.positions()), strategy)

    return Result(curve, bench_curve, len(broker.fills), broker.total_costs,
                  exposure_sum / max(len(curve), 1), journal)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True, help="directory of <SYMBOL>.csv files")
    ap.add_argument("--cash", type=float, default=10_000)
    ap.add_argument("--cost-bps", type=float, default=5.0, help="half-spread per side, basis points")
    ap.add_argument("--fee", type=float, default=0.0, help="flat USD fee per fill")
    ap.add_argument("--fast", type=int, default=20)
    ap.add_argument("--slow", type=int, default=100)
    ap.add_argument("--journal", help="write every decision to this JSONL file")
    a = ap.parse_args()
    res = run(load_dir(a.data), a.cash, a.cost_bps, a.fee, TrendStrategy(a.fast, a.slow))
    if a.journal:
        import json
        with open(a.journal, "w") as f:
            for e in res.journal.entries:
                f.write(json.dumps(e) + "\n")
    print(res.summary())
    if not math.isfinite(res.equity_curve[-1][1]):
        raise SystemExit("equity is not finite; check the input data")


if __name__ == "__main__":
    main()
