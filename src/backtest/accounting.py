from dataclasses import dataclass

from src.models import Trade


@dataclass(slots=True)
class Account:
    starting_cash: float
    cash: float
    inventory: int = 0
    realized_pnl: float = 0.0
    volume: int = 0

    @classmethod
    def create(cls, starting_cash: float) -> "Account":
        return cls(starting_cash=starting_cash, cash=starting_cash)

    def apply_trade(self, trade: Trade, agent_buy_order: bool) -> None:
        notional = trade.price * trade.size
        if agent_buy_order:
            self.cash -= notional
            self.inventory += trade.size
        else:
            self.cash += notional
            self.inventory -= trade.size
        self.volume += trade.size

    def mark_to_market(self, mid_price: float) -> float:
        return self.cash + self.inventory * mid_price

    def pnl(self, mid_price: float) -> float:
        return self.mark_to_market(mid_price) - self.starting_cash
