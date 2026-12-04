from src.models import BookSnapshot, Side
from src.strategy.fixed_spread import FixedSpreadQuoter


def test_fixed_spread_quoter_returns_tick_aligned_two_sided_quote() -> None:
    quoter = FixedSpreadQuoter(quote_size=4, half_spread_ticks=2)

    bid, ask = quoter.quote(
        BookSnapshot(1, best_bid=99.0, best_ask=101.0, bid_size=5, ask_size=6),
        tick_size=1.0,
        order_id_prefix="agent-000001",
    )

    assert bid.side == Side.BUY
    assert ask.side == Side.SELL
    assert bid.price < ask.price
    assert bid.size == ask.size == 4
    assert bid.order_id == "agent-000001-bid"
    assert ask.order_id == "agent-000001-ask"
