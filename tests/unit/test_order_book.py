import pytest

from src.exchange.order_book import LimitOrderBook
from src.models import Order, Side


def test_crossing_order_matches_at_resting_price() -> None:
    book = LimitOrderBook(tick_size=1.0)
    book.add(Order("ask", Side.SELL, 101.0, 2), 1)

    trades = book.add(Order("bid", Side.BUY, 102.0, 3), 2)

    assert len(trades) == 1
    assert trades[0].price == 101.0
    assert trades[0].size == 2
    assert book.best_ask is None
    assert book.best_bid == 102.0


def test_partial_fill_preserves_remaining_size() -> None:
    book = LimitOrderBook(tick_size=1.0)
    book.add(Order("bid", Side.BUY, 100.0, 5), 1)

    trades = book.add(Order("ask", Side.SELL, 100.0, 3), 2)

    assert trades[0].size == 3
    assert book.side_size(Side.BUY, 100.0) == 2


def test_cancel_removes_order() -> None:
    book = LimitOrderBook(tick_size=1.0)
    book.add(Order("bid", Side.BUY, 100.0, 5), 1)

    assert book.cancel("bid")
    assert book.best_bid is None
    assert not book.cancel("bid")


def test_buy_matches_lowest_ask_not_highest() -> None:
    book = LimitOrderBook(tick_size=1.0)
    book.add(Order("ask-high", Side.SELL, 103.0, 1), 1)
    book.add(Order("ask-low", Side.SELL, 102.0, 1), 2)

    trades = book.add(Order("bid", Side.BUY, 103.0, 1), 3)

    assert trades[0].price == 102.0
    assert book.best_ask == 103.0


def test_same_price_orders_match_in_time_priority() -> None:
    book = LimitOrderBook(tick_size=1.0)
    book.add(Order("first", Side.SELL, 101.0, 1), 1)
    book.add(Order("second", Side.SELL, 101.0, 1), 2)

    trades = book.add(Order("buyer", Side.BUY, 101.0, 1), 3)

    assert trades[0].sell_order_id == "first"
    assert book.open_orders[0].order_id == "second"


def test_fractional_tick_prices_are_checked_with_tolerance() -> None:
    book = LimitOrderBook(tick_size=0.1)

    book.add(Order("valid", Side.BUY, 0.3, 1), 1)

    with pytest.raises(ValueError, match="tick size"):
        book.add(Order("invalid", Side.BUY, 0.31, 1), 2)
