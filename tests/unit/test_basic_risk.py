from src.models import Order, Side
from src.risk.basic import BasicRiskLayer


def test_risk_clamps_order_to_position_capacity() -> None:
    risk = BasicRiskLayer(
        tick_size=1.0,
        position_limit=10,
        max_order_size=8,
        max_open_orders=4,
    )
    resting = [Order("resting-buy", Side.BUY, 99.0, 3)]

    approved = risk.approve(
        Order("new-buy", Side.BUY, 98.0, 8),
        inventory=5,
        resting_orders=resting,
    )

    assert approved is not None
    assert approved.size == 2


def test_risk_rejects_invalid_or_crossing_quotes() -> None:
    risk = BasicRiskLayer(
        tick_size=1.0,
        position_limit=10,
        max_order_size=5,
        max_open_orders=4,
    )

    assert risk.approve(
        Order("bad-tick", Side.BUY, 99.5, 1),
        inventory=0,
        resting_orders=[],
    ) is None
    assert risk.approve_pair(
        Order("bid", Side.BUY, 101.0, 1),
        Order("ask", Side.SELL, 100.0, 1),
        inventory=0,
        resting_orders=[],
    ) is None
