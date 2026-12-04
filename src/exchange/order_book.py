from collections import defaultdict

from src.models import Order, Side, Trade


class LimitOrderBook:
    def __init__(self, tick_size: float) -> None:
        if tick_size <= 0:
            raise ValueError("Tick size must be positive")
        self.tick_size = tick_size
        self._bids: dict[float, list[Order]] = defaultdict(list)
        self._asks: dict[float, list[Order]] = defaultdict(list)
        self._orders: dict[str, Order] = {}

    def add(self, order: Order, timestamp: float) -> list[Trade]:
        if order.price <= 0 or order.size <= 0:
            raise ValueError("Order price and size must be positive")
        if abs(order.price / self.tick_size - round(order.price / self.tick_size)) > 1e-9:
            raise ValueError("Order price must align with the tick size")

        remaining = order.size
        trades: list[Trade] = []
        opposite = self._asks if order.side == Side.BUY else self._bids

        def can_cross(incoming: float, resting: float) -> bool:
            if order.side == Side.BUY:
                return incoming >= resting
            return incoming <= resting

        while remaining > 0:
            levels = (
                sorted(opposite)
                if order.side == Side.BUY
                else sorted(opposite, reverse=True)
            )
            if not levels:
                break
            resting_price = levels[0]
            if not can_cross(order.price, resting_price):
                break

            queue = opposite[resting_price]
            resting = queue[0]
            filled = min(remaining, resting.size)
            if order.side == Side.BUY:
                buy_id, sell_id = order.order_id, resting.order_id
            else:
                buy_id, sell_id = resting.order_id, order.order_id
            trades.append(
                Trade(timestamp, buy_id, sell_id, resting_price, filled)
            )
            remaining -= filled

            if filled == resting.size:
                queue.pop(0)
                self._orders.pop(resting.order_id, None)
            else:
                updated = Order(resting.order_id, resting.side, resting.price, resting.size - filled)
                queue[0] = updated
                self._orders[resting.order_id] = updated
            if not queue:
                del opposite[resting_price]

        if remaining > 0:
            resting = Order(order.order_id, order.side, order.price, remaining)
            book = self._bids if order.side == Side.BUY else self._asks
            book[resting.price].append(resting)
            self._orders[resting.order_id] = resting
        return trades

    def cancel(self, order_id: str) -> bool:
        order = self._orders.pop(order_id, None)
        if order is None:
            return False
        book = self._bids if order.side == Side.BUY else self._asks
        queue = book.get(order.price)
        if queue is not None:
            queue[:] = [queued for queued in queue if queued.order_id != order_id]
            if not queue:
                del book[order.price]
        return True

    @property
    def best_bid(self) -> float | None:
        return max(self._bids) if self._bids else None

    @property
    def best_ask(self) -> float | None:
        return min(self._asks) if self._asks else None

    def side_size(self, side: Side, price: float) -> int:
        book = self._bids if side == Side.BUY else self._asks
        return sum(order.size for order in book.get(price, []))

    @property
    def open_orders(self) -> tuple[Order, ...]:
        return tuple(self._orders.values())

