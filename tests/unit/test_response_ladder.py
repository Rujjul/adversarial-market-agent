from src.models import BookSnapshot, Order, Side
from src.strategy.response_ladder import ToxicityResponseLadder


def ladder() -> ToxicityResponseLadder:
    return ToxicityResponseLadder.from_config(
        {
            "widen_threshold": 0.2,
            "size_reduce_threshold": 0.4,
            "skew_threshold": 0.6,
            "pull_threshold": 0.9,
            "max_widen_ticks": 2,
            "reduced_size_multiplier": 0.5,
            "toxic_side_size_multiplier": 0.5,
            "max_skew_ticks": 2,
            "cooldown_seconds": 2.0,
            "reentry_steps": 2,
            "reentry_widen_ticks": 2,
        },
        lot_size=1,
    )


def quote_pair() -> tuple[Order, Order]:
    return (
        Order("agent-bid", Side.BUY, 98.0, 4),
        Order("agent-ask", Side.SELL, 102.0, 4),
    )


def test_toxic_buy_flow_widens_and_skews_ask_and_reduces_ask_size() -> None:
    response = ladder()
    bid, ask = response.adjust(
        *quote_pair(),
        BookSnapshot(1.0, 99.0, 101.0, 10, 10),
        now=1.0,
        toxicity=0.8,
        direction=1.0,
        tick_size=1.0,
    )

    assert bid is not None
    assert ask is not None
    assert bid.price < 98.0
    assert ask.price > 102.0
    assert ask.size < bid.size


def test_pull_cooldown_then_gradual_reentry() -> None:
    response = ladder()
    bid, ask = quote_pair()
    assert response.adjust(
        bid, ask, BookSnapshot(0, 99, 101, 10, 10), 0.0, 0.95, 1.0, 1.0
    ) == (None, None)
    assert response.adjust(
        bid, ask, BookSnapshot(1, 99, 101, 10, 10), 1.0, 0.1, 0.0, 1.0
    ) == (None, None)

    first_reentry = response.adjust(
        bid, ask, BookSnapshot(2, 99, 101, 10, 10), 2.0, 0.1, 0.0, 1.0
    )
    assert first_reentry[0] is not None
    assert first_reentry[0].size == 2
    assert first_reentry[0].price < bid.price

    second_reentry = response.adjust(
        bid, ask, BookSnapshot(3, 99, 101, 10, 10), 3.0, 0.1, 0.0, 1.0
    )
    assert second_reentry == (bid, ask)
