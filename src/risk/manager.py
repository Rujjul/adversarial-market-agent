from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass, field
import math
from typing import Any

from src.exchange.adapter import ExchangeAdapter
from src.models import Order, Side


@dataclass(slots=True)
class RiskManager:
    tick_size: float
    position_limit: int
    max_order_size: int
    max_open_orders: int
    message_rate_limit: int
    message_rate_window_seconds: float
    max_drawdown: float
    stale_market_data_seconds: float
    initial_equity: float
    _message_times: deque[float] = field(default_factory=deque, init=False)
    _last_clock: float = field(default=0.0, init=False)
    peak_equity: float = field(init=False)
    current_drawdown: float = field(default=0.0, init=False)
    kill_switch_triggered: bool = field(default=False, init=False)
    peak_message_count: int = field(default=0, init=False)

    def __post_init__(self) -> None:
        if self.tick_size <= 0:
            raise ValueError("Tick size must be positive")
        if min(
            self.position_limit,
            self.max_order_size,
            self.max_open_orders,
            self.message_rate_limit,
        ) <= 0:
            raise ValueError("Risk limits must be positive")
        if self.message_rate_window_seconds <= 0 or self.max_drawdown <= 0:
            raise ValueError("Rate window and drawdown limit must be positive")
        if self.stale_market_data_seconds < 0:
            raise ValueError("Stale data threshold cannot be negative")
        if not math.isfinite(self.initial_equity):
            raise ValueError("Initial equity must be finite")
        self.peak_equity = self.initial_equity

    @classmethod
    def from_config(cls, config: dict[str, Any]) -> "RiskManager":
        market = config["market"]
        risk = config["risk"]
        return cls(
            tick_size=float(market["tick_size"]),
            position_limit=int(risk["position_limit"]),
            max_order_size=int(risk["max_order_size"]),
            max_open_orders=int(risk["max_open_orders"]),
            message_rate_limit=int(risk["message_rate_limit"]),
            message_rate_window_seconds=float(risk["message_rate_window_seconds"]),
            max_drawdown=float(risk["max_drawdown"]),
            stale_market_data_seconds=float(risk["stale_market_data_seconds"]),
            initial_equity=float(market["starting_cash"]),
        )

    def _advance_clock(self, now: float) -> None:
        if now < self._last_clock:
            raise ValueError("Risk manager clock cannot move backwards")
        self._last_clock = now
        while self._message_times and now - self._message_times[0] >= self.message_rate_window_seconds:
            self._message_times.popleft()

    def observe_equity(self, equity: float) -> bool:
        if not math.isfinite(equity):
            raise ValueError("Equity must be finite")
        self.peak_equity = max(self.peak_equity, equity)
        self.current_drawdown = self.peak_equity - equity
        if self.current_drawdown >= self.max_drawdown:
            self.kill_switch_triggered = True
        return self.kill_switch_triggered

    def message_count(self, now: float) -> int:
        self._advance_clock(now)
        return len(self._message_times)

    def market_data_is_fresh(
        self,
        now: float,
        market_data_timestamp: float,
    ) -> bool:
        return (
            market_data_timestamp <= now
            and now - market_data_timestamp <= self.stale_market_data_seconds
        )

    def authorize_order(
        self,
        order: Order,
        inventory: int,
        resting_orders: Iterable[Order],
        now: float,
        market_data_timestamp: float,
        equity: float,
    ) -> Order | None:
        self._advance_clock(now)
        self.observe_equity(equity)
        orders = tuple(resting_orders)
        if (
            self.kill_switch_triggered
            or not self.market_data_is_fresh(now, market_data_timestamp)
            or abs(inventory) > self.position_limit
            or order.price <= 0
            or order.size <= 0
            or not self._price_is_valid(order.price)
            or len(orders) >= self.max_open_orders
            or any(item.order_id == order.order_id for item in orders)
        ):
            return None

        resting_buys = sum(item.size for item in orders if item.side == Side.BUY)
        resting_sells = sum(item.size for item in orders if item.side == Side.SELL)
        worst_long = inventory + resting_buys
        worst_short = inventory - resting_sells
        if worst_long > self.position_limit or worst_short < -self.position_limit:
            return None

        if order.side == Side.BUY:
            if any(order.price >= item.price for item in orders if item.side == Side.SELL):
                return None
            capacity = self.position_limit - worst_long
        else:
            if any(order.price <= item.price for item in orders if item.side == Side.BUY):
                return None
            capacity = self.position_limit + worst_short

        approved_size = min(order.size, self.max_order_size, capacity)
        if approved_size <= 0:
            return None
        return Order(order.order_id, order.side, order.price, approved_size)

    def quote_prices_are_valid(self, bid: Order | None, ask: Order | None) -> bool:
        if bid is not None and bid.side != Side.BUY:
            return False
        if ask is not None and ask.side != Side.SELL:
            return False
        if bid is not None and ask is not None and bid.price >= ask.price:
            return False
        return True

    def record_submit(self, now: float, active_orders_after: int) -> bool:
        self._advance_clock(now)
        if self.kill_switch_triggered or not 0 < active_orders_after <= self.max_open_orders:
            return False
        if len(self._message_times) + 1 + active_orders_after > self.message_rate_limit:
            return False
        self._message_times.append(now)
        self.peak_message_count = max(self.peak_message_count, len(self._message_times))
        return True

    def record_cancel(self, now: float, active_orders_before: int) -> bool:
        self._advance_clock(now)
        if active_orders_before <= 0:
            return False
        remaining_orders = active_orders_before - 1
        if len(self._message_times) + 1 + remaining_orders > self.message_rate_limit:
            return False
        self._message_times.append(now)
        self.peak_message_count = max(self.peak_message_count, len(self._message_times))
        return True

    def cancel_all(
        self,
        exchange: ExchangeAdapter,
        resting_orders: Iterable[Order],
        now: float,
    ) -> None:
        orders = tuple(resting_orders)
        remaining = len(orders)
        for order in orders:
            if not self.record_cancel(now, remaining):
                raise RuntimeError("Risk layer exhausted reserved cancellation capacity")
            if not exchange.cancel(order.order_id):
                raise RuntimeError(f"Unable to cancel resting order {order.order_id}")
            remaining -= 1

    def assert_invariants(
        self,
        inventory: int,
        resting_orders: Iterable[Order],
        now: float,
    ) -> None:
        self._advance_clock(now)
        orders = tuple(resting_orders)
        buys = [order for order in orders if order.side == Side.BUY]
        sells = [order for order in orders if order.side == Side.SELL]
        assert abs(inventory) <= self.position_limit
        assert inventory + sum(order.size for order in buys) <= self.position_limit
        assert inventory - sum(order.size for order in sells) >= -self.position_limit
        assert len(orders) <= self.max_open_orders
        assert all(0 < order.size <= self.max_order_size for order in orders)
        assert all(order.price > 0 and self._price_is_valid(order.price) for order in orders)
        assert not buys or not sells or max(order.price for order in buys) < min(
            order.price for order in sells
        )
        assert self.message_count(now) <= self.message_rate_limit
        assert self.message_count(now) + len(orders) <= self.message_rate_limit
        if self.kill_switch_triggered:
            assert not orders

    def _price_is_valid(self, price: float) -> bool:
        return abs(price / self.tick_size - round(price / self.tick_size)) <= 1e-9
