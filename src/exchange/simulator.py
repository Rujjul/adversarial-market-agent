from src.exchange.adapter import ExchangeAdapter
from src.exchange.order_book import LimitOrderBook
from src.models import BookSnapshot, Order, Side, Trade


class Simulator(ExchangeAdapter):
    def __init__(self, tick_size: float, timestamp: float = 0.0) -> None:
        self.book = LimitOrderBook(tick_size)
        self.timestamp = timestamp

    def advance_time(self, seconds: float) -> None:
        if seconds < 0:
            raise ValueError("Simulator time cannot move backwards")
        self.timestamp += seconds

    def submit(self, order: Order) -> list[Trade]:
        return self.book.add(order, self.timestamp)

    def cancel(self, order_id: str) -> bool:
        return self.book.cancel(order_id)

    def snapshot(self) -> BookSnapshot:
        bid = self.book.best_bid
        ask = self.book.best_ask
        bid_size = self.book.side_size(Side.BUY, bid) if bid is not None else 0
        ask_size = self.book.side_size(Side.SELL, ask) if ask is not None else 0
        return BookSnapshot(self.timestamp, bid, ask, bid_size, ask_size)

