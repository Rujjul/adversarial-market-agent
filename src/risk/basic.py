from collections.abc import Iterable
from dataclasses import dataclass

from src.models import Order, Side


@dataclass(frozen=True, slots=True)
class BasicRiskLayer:
    tick_size: float
    position_limit: int
    max_order_size: int
    max_open_orders: int

    def approve(
        self,
        order: Order,
        inventory: int,
        resting_orders: Iterable[Order],
    ) -> Order | None:
        orders = tuple(resting_orders)
        if (
            self.tick_size <= 0
            or self.position_limit <= 0
            or self.max_order_size <= 0
            or self.max_open_orders <= 0
            or abs(inventory) > self.position_limit
            or order.price <= 0
            or order.size <= 0
            or abs(order.price / self.tick_size - round(order.price / self.tick_size)) > 1e-9
            or len(orders) >= self.max_open_orders
        ):
            return None

        resting_buys = sum(item.size for item in orders if item.side == Side.BUY)
        resting_sells = sum(item.size for item in orders if item.side == Side.SELL)
        worst_long = inventory + resting_buys
        worst_short = inventory - resting_sells
        if worst_long > self.position_limit or worst_short < -self.position_limit:
            return None

        if order.side == Side.BUY:
            capacity = self.position_limit - worst_long
        else:
            capacity = self.position_limit + worst_short
        approved_size = min(order.size, self.max_order_size, capacity)
        if approved_size <= 0:
            return None
        return Order(order.order_id, order.side, order.price, approved_size)

    def approve_pair(
        self,
        bid: Order,
        ask: Order,
        inventory: int,
        resting_orders: Iterable[Order],
    ) -> tuple[Order, Order] | None:
        if bid.side != Side.BUY or ask.side != Side.SELL or bid.price >= ask.price:
            return None
        resting = tuple(resting_orders)
        approved_bid = self.approve(bid, inventory, resting)
        if approved_bid is None:
            return None
        approved_ask = self.approve(ask, inventory, (*resting, approved_bid))
        if approved_ask is None:
            return None
        return approved_bid, approved_ask
