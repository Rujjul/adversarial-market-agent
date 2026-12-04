import math

import pytest

from src.models import BookSnapshot, Side
from src.strategy.avellaneda_stoikov import AvellanedaStoikovQuoter


def build_quoter() -> AvellanedaStoikovQuoter:
    return AvellanedaStoikovQuoter(
        risk_aversion=0.2,
        volatility=0.5,
        market_order_intensity=1.0,
        horizon_seconds=10.0,
        minimum_half_spread_ticks=1,
        fee_per_unit=0.1,
        quote_size=4,
        lot_size=1,
        position_limit=10,
    )


def test_reservation_price_and_spread_match_as_formula() -> None:
    quoter = build_quoter()

    reservation, half_spread = quoter.reservation_price_and_half_spread(
        fair_price=100.0,
        inventory=2,
        elapsed_seconds=0.0,
        tick_size=1.0,
    )

    risk_term = 0.2 * 0.5**2 * 10.0
    expected_half_spread = max(
        (risk_term + 2.0 / 0.2 * math.log1p(0.2 / 1.0)) / 2.0,
        1.1,
    )
    assert reservation == pytest.approx(100.0 - 2 * risk_term)
    assert half_spread == pytest.approx(expected_half_spread)


def test_quotes_skew_and_scale_sizes_with_inventory() -> None:
    quoter = build_quoter()
    snapshot = BookSnapshot(0.0, 99.0, 101.0, 5, 5)

    bid, ask = quoter.quote(snapshot, 5, 0.0, 1.0, "test")

    assert bid is not None
    assert ask is not None
    assert bid.price < ask.price
    assert bid.price < 99.0
    assert ask.price < 101.0
    assert bid.size < ask.size


def test_at_position_limit_only_quotes_toward_flat() -> None:
    quoter = build_quoter()
    snapshot = BookSnapshot(0.0, 99.0, 101.0, 5, 5)

    bid, ask = quoter.quote(snapshot, 10, 0.0, 1.0, "limit")

    assert bid is None
    assert ask is not None
    assert ask.side == Side.SELL
