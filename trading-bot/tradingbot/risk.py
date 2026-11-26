"""Hard limits the bot can never override. Checked before every order."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class RiskLimits:
    max_position_pct: float = 0.20  # one symbol may be at most this share of equity
    max_gross_exposure_pct: float = 0.90  # all positions together
    daily_loss_limit_pct: float = 0.03  # equity drop from day start that trips the kill switch
    max_trades_per_day: int = 10
    min_trade_usd: float = 50.0


@dataclass
class RiskManager:
    limits: RiskLimits
    day: str | None = None
    day_start_equity: float = 0.0
    trades_today: int = 0
    halted: bool = False
    halt_reason: str = ""
    events: list[str] = field(default_factory=list)

    def start_day(self, day: str, equity: float) -> None:
        if day != self.day:
            self.day, self.day_start_equity, self.trades_today = day, equity, 0
            self.halted, self.halt_reason = False, ""

    def check_equity(self, equity: float) -> None:
        floor = self.day_start_equity * (1 - self.limits.daily_loss_limit_pct)
        if not self.halted and equity < floor:
            self.halted = True
            self.halt_reason = f"daily loss limit: equity {equity:.2f} < {floor:.2f}"
            self.events.append(f"{self.day} HALT {self.halt_reason}")

    def size_open(self, symbol: str, wanted_usd: float, equity: float, gross_usd: float,
                  current_usd: float, cash: float) -> tuple[float, str]:
        """Return (allowed amount, reason). Amount 0 means the order is blocked."""
        if self.halted:
            return 0.0, f"halted ({self.halt_reason})"
        if self.trades_today >= self.limits.max_trades_per_day:
            return 0.0, "max trades per day reached"
        room = min(
            wanted_usd,
            equity * self.limits.max_position_pct - current_usd,
            equity * self.limits.max_gross_exposure_pct - gross_usd,
            cash,
        )
        if room < self.limits.min_trade_usd:
            return 0.0, f"size {room:.2f} below minimum {self.limits.min_trade_usd:.2f}"
        return room, "ok"

    def can_close(self) -> tuple[bool, str]:
        # Closing reduces risk, so it is allowed even when halted; only the trade cap applies,
        # and the cap is lifted while halted so the bot can always flatten.
        if not self.halted and self.trades_today >= self.limits.max_trades_per_day:
            return False, "max trades per day reached"
        return True, "ok"

    def record_trade(self) -> None:
        self.trades_today += 1
