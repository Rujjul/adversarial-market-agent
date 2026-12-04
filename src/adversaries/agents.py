from collections import deque
from dataclasses import dataclass
import math
import random
from typing import Any

from src.models import BookSnapshot, Order, Side


@dataclass(frozen=True, slots=True)
class AdversaryAction:
    orders: tuple[Order, ...] = ()
    cancellations: tuple[Order, ...] = ()


class NoiseTrader:
    def __init__(self, seed: int, tick_size: float, parameters: dict[str, Any]) -> None:
        self.rng = random.Random(seed)
        self.tick_size = tick_size
        self.price_offsets = [int(value) for value in parameters["price_offset_ticks"]]
        self.min_order_size = int(parameters["min_order_size"])
        self.max_order_size = int(parameters["max_order_size"])

    def actions(
        self,
        event_index: int,
        snapshot: BookSnapshot,
        fair_price: float,
        tick_size: float,
        shocks: dict[int, dict[str, Any]],
    ) -> list[AdversaryAction]:
        del snapshot, tick_size, shocks
        side = Side.BUY if self.rng.random() < 0.5 else Side.SELL
        offset = self.rng.choice(self.price_offsets)
        price = round((fair_price + offset * self.tick_size) / self.tick_size) * self.tick_size
        order = Order(
            f"noise-{event_index}",
            side,
            max(self.tick_size, price),
            self.rng.randint(self.min_order_size, self.max_order_size),
        )
        return [AdversaryAction(orders=(order,))]


class InformedTrader:
    def __init__(self, parameters: dict[str, Any]) -> None:
        self.size = int(parameters["size"])
        self.aggressive_offset_ticks = int(parameters["aggressive_offset_ticks"])

    def actions(
        self,
        event_index: int,
        snapshot: BookSnapshot,
        fair_price: float,
        tick_size: float,
        shocks: dict[int, dict[str, Any]],
    ) -> list[AdversaryAction]:
        upcoming = shocks.get(event_index + 1)
        if upcoming is None:
            return []
        side = Side.BUY if int(upcoming["direction"]) > 0 else Side.SELL
        order = _marketable_order(
            f"informed-{event_index}",
            side,
            self.size,
            self.aggressive_offset_ticks,
            snapshot,
            fair_price,
            tick_size,
        )
        return [AdversaryAction(orders=(order,))]


class MomentumIgnitor:
    def __init__(self, parameters: dict[str, Any]) -> None:
        self.cycle_events = int(parameters["cycle_events"])
        self.buy_phase_events = int(parameters["buy_phase_events"])
        self.trade_every_events = int(parameters["trade_every_events"])
        self.size = int(parameters["size"])
        self.aggressive_offset_ticks = int(parameters["aggressive_offset_ticks"])
        if not 0 < self.buy_phase_events < self.cycle_events:
            raise ValueError("Momentum phases must fit within a positive cycle")
        if min(self.trade_every_events, self.size) <= 0:
            raise ValueError("Momentum interval and size must be positive")

    def actions(
        self,
        event_index: int,
        snapshot: BookSnapshot,
        fair_price: float,
        tick_size: float,
        shocks: dict[int, dict[str, Any]],
    ) -> list[AdversaryAction]:
        del shocks
        if event_index % self.trade_every_events != 0:
            return []
        phase = event_index % self.cycle_events
        side = Side.BUY if phase < self.buy_phase_events else Side.SELL
        order = _marketable_order(
            f"momentum-{event_index}",
            side,
            self.size,
            self.aggressive_offset_ticks,
            snapshot,
            fair_price,
            tick_size,
        )
        return [AdversaryAction(orders=(order,))]


class Spoofer:
    def __init__(
        self,
        seed: int,
        tick_size: float,
        parameters: dict[str, Any],
    ) -> None:
        self.rng = random.Random(seed)
        self.tick_size = tick_size
        self.interval_events = int(parameters["interval_events"])
        self.size = int(parameters["size"])
        self._active_order: Order | None = None
        self._counter = 0
        if min(self.interval_events, self.size) <= 0:
            raise ValueError("Spoof interval and order size must be positive")

    def actions(
        self,
        event_index: int,
        snapshot: BookSnapshot,
        fair_price: float,
        tick_size: float,
        shocks: dict[int, dict[str, Any]],
    ) -> list[AdversaryAction]:
        del fair_price, tick_size, shocks
        result: list[AdversaryAction] = []
        if self._active_order is not None:
            result.append(AdversaryAction(cancellations=(self._active_order,)))
            self._active_order = None
        if event_index % self.interval_events != 0:
            return result
        side = Side.BUY if self.rng.random() < 0.5 else Side.SELL
        price = snapshot.best_bid if side == Side.BUY else snapshot.best_ask
        if price is None:
            return result
        self._counter += 1
        order = Order(f"spoofer-{self._counter}", side, price, self.size)
        self._active_order = order
        result.append(AdversaryAction(orders=(order,)))
        return result


class QuoteStuffer:
    def __init__(
        self,
        seed: int,
        tick_size: float,
        parameters: dict[str, Any],
    ) -> None:
        self.rng = random.Random(seed)
        self.tick_size = tick_size
        self.orders_per_event = int(parameters["orders_per_event"])
        self.retained_orders = int(parameters["retained_orders"])
        self.price_offsets = [int(value) for value in parameters["price_offset_ticks"]]
        self._active_orders: deque[Order] = deque()
        self._counter = 0
        if min(self.orders_per_event, self.retained_orders) <= 0:
            raise ValueError("Quote-stuffing order counts must be positive")

    def actions(
        self,
        event_index: int,
        snapshot: BookSnapshot,
        fair_price: float,
        tick_size: float,
        shocks: dict[int, dict[str, Any]],
    ) -> list[AdversaryAction]:
        del shocks
        result: list[AdversaryAction] = []
        for _ in range(self.orders_per_event):
            cancellations: tuple[Order, ...] = ()
            if len(self._active_orders) >= self.retained_orders:
                cancellations = (self._active_orders.popleft(),)
            side = Side.BUY if self.rng.random() < 0.5 else Side.SELL
            offset = self.rng.choice(self.price_offsets)
            price = round((fair_price + offset * self.tick_size) / self.tick_size) * self.tick_size
            if side == Side.BUY and snapshot.best_ask is not None and price >= snapshot.best_ask:
                price = snapshot.best_bid or snapshot.best_ask - self.tick_size
            elif side == Side.SELL and snapshot.best_bid is not None and price <= snapshot.best_bid:
                price = snapshot.best_ask or snapshot.best_bid + self.tick_size
            price = max(self.tick_size, price)
            self._counter += 1
            order = Order(f"stuffer-{event_index}-{self._counter}", side, price, 1)
            self._active_orders.append(order)
            result.append(
                AdversaryAction(orders=(order,), cancellations=cancellations)
            )
        return result


def create_adversary(
    agent_type: str,
    seed: int,
    tick_size: float,
    parameters: dict[str, Any],
) -> NoiseTrader | InformedTrader | MomentumIgnitor | Spoofer | QuoteStuffer:
    if agent_type == "noise":
        return NoiseTrader(seed, tick_size, parameters)
    if agent_type == "informed":
        return InformedTrader(parameters)
    if agent_type == "momentum":
        return MomentumIgnitor(parameters)
    if agent_type == "spoofer":
        return Spoofer(seed, tick_size, parameters)
    if agent_type == "quote_stuffer":
        return QuoteStuffer(seed, tick_size, parameters)
    raise ValueError(f"Unknown adversary type: {agent_type}")


def _marketable_order(
    order_id: str,
    side: Side,
    size: int,
    aggressive_offset_ticks: int,
    snapshot: BookSnapshot,
    fair_price: float,
    tick_size: float,
) -> Order:
    if side == Side.BUY:
        base_price = snapshot.best_ask if snapshot.best_ask is not None else fair_price
        price = base_price + aggressive_offset_ticks * tick_size
        price = math.ceil(price / tick_size - 1e-12) * tick_size
    else:
        base_price = snapshot.best_bid if snapshot.best_bid is not None else fair_price
        price = base_price - aggressive_offset_ticks * tick_size
        price = math.floor(price / tick_size + 1e-12) * tick_size
    return Order(order_id, side, max(tick_size, price), size)
