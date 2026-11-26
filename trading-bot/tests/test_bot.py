"""Logic tests on synthetic price series. These check the plumbing, not profitability."""
import unittest

from tradingbot.backtest import run
from tradingbot.broker import PaperBroker
from tradingbot.engine import Journal, execute
from tradingbot.etoro_broker import EtoroBroker
from tradingbot.models import Bar
from tradingbot.risk import RiskLimits, RiskManager
from tradingbot.strategy import TrendStrategy


def series(closes, start_day=0):
    bars, prev = [], closes[0]
    for i, c in enumerate(closes):
        d = f"2020-{1 + (start_day + i) // 28:02d}-{1 + (start_day + i) % 28:02d}"
        bars.append(Bar(d, prev, max(prev, c), min(prev, c), c))
        prev = c
    return bars


class StrategyTests(unittest.TestCase):
    def test_long_in_uptrend_flat_in_downtrend(self):
        st = TrendStrategy(fast=5, slow=20)
        self.assertTrue(st.wants_long(series([100 + i for i in range(30)]), False))
        self.assertFalse(st.wants_long(series([130 - i for i in range(30)]), False))

    def test_needs_enough_history(self):
        self.assertFalse(TrendStrategy(5, 20).wants_long(series([100 + i for i in range(10)]), False))


class BrokerTests(unittest.TestCase):
    def test_round_trip_costs_money(self):
        b = PaperBroker(1000, cost_bps_per_side=10, fee_per_trade=1)
        b.open_long("X", 500, 100)
        b.close("X", 100)
        self.assertLess(b.cash(), 1000)
        self.assertAlmostEqual(1000 - b.cash(), b.total_costs, places=6)

    def test_cannot_overspend(self):
        with self.assertRaises(ValueError):
            PaperBroker(100).open_long("X", 200, 10)


class RiskTests(unittest.TestCase):
    def test_position_cap(self):
        r = RiskManager(RiskLimits(max_position_pct=0.2))
        r.start_day("d", 10_000)
        amt, _ = r.size_open("X", 5_000, 10_000, 0, 0, 10_000)
        self.assertAlmostEqual(amt, 2_000)

    def test_kill_switch_flattens_and_blocks_opens(self):
        broker = PaperBroker(10_000, cost_bps_per_side=0)
        risk = RiskManager(RiskLimits(daily_loss_limit_pct=0.03, max_position_pct=0.5))
        j = Journal()
        execute("d1", {"X": True}, {"X": 100}, broker, risk, j)
        risk.start_day("d1", 10_000)
        # same day, price collapses 20% -> 50% position loses 10% of equity
        execute("d1", {"X": True, "Y": True}, {"X": 80, "Y": 50}, broker, risk, j)
        self.assertTrue(risk.halted)
        self.assertEqual(broker.positions(), {})
        self.assertTrue(any(e["action"] == "open_blocked" for e in j.entries))

    def test_real_mode_refused_by_default(self):
        with self.assertRaises(PermissionError):
            EtoroBroker("k", "u", mode="real")


class BacktestTests(unittest.TestCase):
    def test_trades_execute_at_next_open_not_same_close(self):
        # Flat, then a jump. The signal fires on the jump's close; the fill must be at the next open.
        closes = [100] * 25 + [120] + [121] * 5
        res = run({"X": series(closes)}, cost_bps=0, strategy=TrendStrategy(5, 20))
        first_open = next(e for e in res.journal.entries if e["action"] == "open")
        self.assertEqual(first_open["price"], 120)  # next day's open == previous close (120)
        self.assertNotEqual(first_open["day"], series(closes)[25].date)

    def test_benchmark_and_strategy_curves_align(self):
        res = run({"A": series([100 + i for i in range(150)]), "B": series([200 - i for i in range(150)])})
        self.assertEqual(len(res.equity_curve), len(res.benchmark_curve))
        self.assertIn("buy&hold", res.summary())


if __name__ == "__main__":
    unittest.main()
