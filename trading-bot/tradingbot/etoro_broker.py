"""eToro broker adapter: NOT IMPLEMENTED YET.

eToro's public API (public-api.etoro.com) supports demo and real accounts, but its
docs currently disagree about which order endpoints are live (v1 order routes were
recently removed). The endpoint paths, headers and fields will be filled in from the
live API reference, not guessed.

Safety rule baked in: this adapter refuses the real account unless explicitly allowed.
"""
from __future__ import annotations

from .models import Fill, Position


class EtoroBroker:
    def __init__(self, api_key: str, user_key: str, mode: str = "demo", allow_real: bool = False):
        if mode not in ("demo", "real"):
            raise ValueError("mode must be 'demo' or 'real'")
        if mode == "real" and not allow_real:
            raise PermissionError("real-money trading needs allow_real=True; validate on demo first")
        self.mode = mode
        self._api_key, self._user_key = api_key, user_key

    def _todo(self):
        raise NotImplementedError("eToro endpoints not wired up yet; see module docstring")

    def cash(self) -> float: self._todo()
    def positions(self) -> dict[str, Position]: self._todo()
    def equity(self, prices: dict[str, float]) -> float: self._todo()
    def open_long(self, symbol: str, amount_usd: float, price: float) -> Fill: self._todo()
    def close(self, symbol: str, price: float) -> Fill: self._todo()
