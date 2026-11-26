# trading-bot

A small, rules-based, long-only trading bot meant to run on an eToro **demo** account first.
It is built so that a person (or Claude, during scheduled reviews) can supervise it through
a journal of every decision. Fast, mechanical work (signals, sizing, stops) lives in code;
judgment (reviewing results, changing rules) stays with people.

**Status:** strategy, risk limits, paper broker and backtester work and are tested.
The eToro adapter (`tradingbot/etoro_broker.py`) is a stub until the live API docs are checked.

## What it trades (initial plan)

A handful of liquid US ETFs, e.g. `SPY QQQ IWM GLD TLT`, on **daily bars**, long-only, no leverage.

Why this instead of intraday day trading:
- Decisions are made once a day on completed bars, which fits a bot that is supervised
  at most hourly. Seconds-level reaction isn't needed.
- Unleveraged buys avoid the overnight financing fees eToro charges on leveraged/CFD positions
  (check the fee page for your region).
- Few trades per month, so spreads don't eat the result. Crypto on eToro carries a
  percentage fee on every trade, which makes frequent trading a losing game from the start.

## Layout

| file | what it does |
| --- | --- |
| `tradingbot/strategy.py` | Trend rule: enter when close > 20-day and 100-day average, exit below the 20-day |
| `tradingbot/risk.py` | Hard limits: 20% max per position, 90% max invested, 3% daily loss kill switch, trade cap |
| `tradingbot/broker.py` | Broker interface + `PaperBroker` that charges spread and fees |
| `tradingbot/engine.py` | One decision step shared by backtest and live; writes the journal |
| `tradingbot/backtest.py` | Daily backtest vs equal-weight buy-and-hold, costs included, next-open fills |
| `tradingbot/etoro_broker.py` | eToro adapter (stub). Refuses the real account unless `allow_real=True` |

## Usage

```bash
# Backtest: one CSV per symbol (Date,Open,High,Low,Close[,Volume]), e.g. data/SPY.csv
python -m tradingbot.backtest --data data/ --cost-bps 5 --journal journal.jsonl

# Tests (stdlib only, no installs needed)
python -m unittest discover -s tests -v
```

The daily-loss kill switch is mainly a live-trading safeguard: a daily-bar backtest only
checks equity once per day, so it rarely fires there.

## Before any real money

1. Backtest on real history for the chosen ETFs, with costs set to your account's spreads.
2. Run on the eToro demo account for several weeks; review the journal daily.
3. Only then consider real money, small, with `allow_real=True` set deliberately.
