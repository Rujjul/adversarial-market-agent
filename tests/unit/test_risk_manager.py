from src.models import Order, Side
from src.risk.manager import RiskManager
from src.exchange.simulator import Simulator


def build_risk_manager(
    *,
    message_rate_limit: int = 10,
    stale_market_data_seconds: float = 1.0,
    max_drawdown: float = 20.0,
) -> RiskManager:
    return RiskManager(
        tick_size=1.0,
        position_limit=10,
        max_order_size=5,
        max_open_orders=4,
        message_rate_limit=message_rate_limit,
        message_rate_window_seconds=2.0,
        max_drawdown=max_drawdown,
        stale_market_data_seconds=stale_market_data_seconds,
        initial_equity=1000.0,
    )


def test_risk_clamps_to_worst_case_inventory_and_order_size() -> None:
    risk = build_risk_manager()
    resting = [Order("resting-buy", Side.BUY, 99.0, 3)]

    approved = risk.authorize_order(
        Order("new-buy", Side.BUY, 98.0, 8),
        inventory=5,
        resting_orders=resting,
        now=0.0,
        market_data_timestamp=0.0,
        equity=1000.0,
    )

    assert approved is not None
    assert approved.size == 2


def test_risk_rejects_self_crossing_and_invalid_tick() -> None:
    risk = build_risk_manager()
    resting_sell = [Order("ask", Side.SELL, 100.0, 1)]

    assert risk.authorize_order(
        Order("crossing-bid", Side.BUY, 100.0, 1),
        0,
        resting_sell,
        0.0,
        0.0,
        1000.0,
    ) is None
    assert risk.authorize_order(
        Order("off-tick", Side.BUY, 99.5, 1),
        0,
        [],
        0.0,
        0.0,
        1000.0,
    ) is None


def test_stale_data_blocks_quotes_only_above_configured_age() -> None:
    risk = build_risk_manager(stale_market_data_seconds=2.0)
    order = Order("bid", Side.BUY, 99.0, 1)

    assert risk.authorize_order(order, 0, [], 3.0, 1.0, 1000.0) is not None
    assert risk.authorize_order(order, 0, [], 3.01, 1.0, 1000.0) is None
    assert risk.authorize_order(order, 0, [], 4.0, 4.0, 1000.0) is not None


def test_drawdown_kill_switch_blocks_orders() -> None:
    risk = build_risk_manager(max_drawdown=20.0)
    risk.observe_equity(979.0)

    approved = risk.authorize_order(
        Order("bid", Side.BUY, 99.0, 1),
        0,
        [],
        0.0,
        0.0,
        979.0,
    )

    assert risk.kill_switch_triggered
    assert approved is None


def test_drawdown_cancels_orders_and_blocks_new_quotes() -> None:
    risk = build_risk_manager()
    exchange = Simulator(tick_size=1.0)
    bid = Order("agent-bid", Side.BUY, 99.0, 1)
    ask = Order("agent-ask", Side.SELL, 101.0, 1)
    assert risk.record_submit(0.0, 1)
    exchange.submit(bid)
    assert risk.record_submit(0.0, 2)
    exchange.submit(ask)

    risk.observe_equity(979.0)
    risk.cancel_all(exchange, exchange.book.open_orders, now=0.0)

    assert not exchange.book.open_orders
    risk.assert_invariants(0, exchange.book.open_orders, 0.0)
    assert risk.authorize_order(
        Order("blocked-bid", Side.BUY, 99.0, 1),
        0,
        [],
        0.0,
        0.0,
        979.0,
    ) is None


def test_rate_limiter_reserves_capacity_to_cancel_resting_orders() -> None:
    risk = build_risk_manager(message_rate_limit=4)

    assert risk.record_submit(0.0, active_orders_after=1)
    assert risk.record_submit(0.0, active_orders_after=2)
    assert risk.record_cancel(0.0, active_orders_before=2)
    assert risk.record_cancel(0.0, active_orders_before=1)
    assert risk.message_count(0.0) == 4
    assert not risk.record_submit(0.0, active_orders_after=1)
    assert risk.message_count(2.0) == 0


def test_quote_pair_rejects_crossed_prices() -> None:
    risk = build_risk_manager()

    assert not risk.quote_prices_are_valid(
        Order("bid", Side.BUY, 101.0, 1),
        Order("ask", Side.SELL, 100.0, 1),
    )
    assert risk.quote_prices_are_valid(
        Order("bid", Side.BUY, 99.0, 1),
        Order("ask", Side.SELL, 100.0, 1),
    )
