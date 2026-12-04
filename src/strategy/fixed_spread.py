from src.models import BookSnapshot, Order, Side


class FixedSpreadQuoter:
    def __init__(self, quote_size: int, half_spread_ticks: int) -> None:
        self.quote_size = quote_size
        self.half_spread_ticks = half_spread_ticks

    def quote(
        self,
        snapshot: BookSnapshot,
        tick_size: float,
        order_id_prefix: str = "agent",
    ) -> tuple[Order, Order]:
        if snapshot.best_bid is None or snapshot.best_ask is None:
            raise ValueError("Cannot quote without a two-sided market")
        mid = (snapshot.best_bid + snapshot.best_ask) / 2
        offset = self.half_spread_ticks * tick_size
        bid_price = round((mid - offset) / tick_size) * tick_size
        ask_price = round((mid + offset) / tick_size) * tick_size
        if bid_price >= ask_price:
            bid_price = round((mid - offset) / tick_size) * tick_size
            ask_price = round((mid + offset) / tick_size) * tick_size
        return (
            Order(f"{order_id_prefix}-bid", Side.BUY, bid_price, self.quote_size),
            Order(f"{order_id_prefix}-ask", Side.SELL, ask_price, self.quote_size),
        )
