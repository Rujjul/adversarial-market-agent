from dataclasses import dataclass

from src.models import Trade


@dataclass(slots=True)
class Account:
    starting_cash: float
    cash: float
    inventory: int = 0
    realized_pnl: float = 0.0
    volume: int = 0
    average_entry_price: float = 0.0

    @classmethod
    def create(cls, starting_cash: float) -> "Account":
        return cls(starting_cash=starting_cash, cash=starting_cash)

    def apply_trade(self, trade: Trade, agent_buy_order: bool) -> None:
        if trade.size <= 0 or trade.price <= 0:
            raise ValueError("Trade price and size must be positive")

        signed_size = trade.size if agent_buy_order else -trade.size
        old_inventory = self.inventory
        new_inventory = old_inventory + signed_size
        notional = trade.price * trade.size
        if agent_buy_order:
            self.cash -= notional
        else:
            self.cash += notional

        if old_inventory == 0 or (old_inventory > 0) == (signed_size > 0):
            self.average_entry_price = (
                abs(old_inventory) * self.average_entry_price + trade.size * trade.price
            ) / abs(new_inventory)
        else:
            closed_size = min(abs(old_inventory), trade.size)
            if old_inventory > 0:
                self.realized_pnl += closed_size * (trade.price - self.average_entry_price)
            else:
                self.realized_pnl += closed_size * (self.average_entry_price - trade.price)
            if new_inventory == 0:
                self.average_entry_price = 0.0
            elif (new_inventory > 0) != (old_inventory > 0):
                self.average_entry_price = trade.price

        self.inventory = new_inventory
        self.volume += trade.size

    def mark_to_market(self, mid_price: float) -> float:
        return self.cash + self.inventory * mid_price

    def pnl(self, mid_price: float) -> float:
        return self.mark_to_market(mid_price) - self.starting_cash
