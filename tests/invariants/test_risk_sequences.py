from hypothesis import given, settings, strategies as st

from src.exchange.simulator import Simulator
from src.models import Order, Side
from src.risk.manager import RiskManager


@settings(max_examples=100, deadline=None)
@given(
    st.lists(
        st.tuples(
            st.sampled_from(
                ["quote", "cancel", "fill", "market", "advance", "drawdown"]
            ),
            st.sampled_from([0.0, 0.1, 0.5, 1.0, 2.5]),
            st.sampled_from([Side.BUY, Side.SELL]),
            st.integers(min_value=1, max_value=8),
            st.integers(min_value=-3, max_value=3),
        ),
        min_size=100,
        max_size=100,
    )
)
def test_risk_invariants_after_generated_event_sequences(
    events: list[tuple[str, float, Side, int, int]],
) -> None:
    risk = RiskManager(
        tick_size=1.0,
        position_limit=12,
        max_order_size=5,
        max_open_orders=4,
        message_rate_limit=12,
        message_rate_window_seconds=2.0,
        max_drawdown=10.0,
        stale_market_data_seconds=1.0,
        initial_equity=100.0,
    )
    exchange = Simulator(tick_size=1.0)
    inventory = 0
    equity = 100.0
    now = 0.0
    market_data_timestamp = 0.0

    for event_index, (action, elapsed, side, requested_size, offset) in enumerate(events):
        now += elapsed
        if action == "market":
            market_data_timestamp = now
        elif action == "quote":
            order = Order(
                f"agent-{event_index}",
                side,
                100.0 + offset,
                requested_size,
            )
            approved = risk.authorize_order(
                order,
                inventory,
                exchange.book.open_orders,
                now,
                market_data_timestamp,
                equity,
            )
            if approved is not None and risk.record_submit(
                now,
                len(exchange.book.open_orders) + 1,
            ):
                exchange.submit(approved)
        elif action == "cancel" and exchange.book.open_orders:
            if risk.record_cancel(now, len(exchange.book.open_orders)):
                order = exchange.book.open_orders[0]
                assert exchange.cancel(order.order_id)
        elif action == "fill" and exchange.book.open_orders:
            order = exchange.book.open_orders[0]
            filled = min(order.size, requested_size)
            inventory += filled if order.side == Side.BUY else -filled
            remaining = order.size - filled
            if remaining:
                updated = Order(order.order_id, order.side, order.price, remaining)
                exchange.book.cancel(order.order_id)
                exchange.book.add(updated, now)
            else:
                exchange.book.cancel(order.order_id)
        elif action == "drawdown":
            equity -= risk.max_drawdown + 1.0
            risk.observe_equity(equity)
            if risk.kill_switch_triggered:
                risk.cancel_all(exchange, exchange.book.open_orders, now)

        risk.assert_invariants(inventory, exchange.book.open_orders, now)
        assert risk.message_count(now) <= risk.message_rate_limit
        if not risk.market_data_is_fresh(now, market_data_timestamp):
            stale_order = Order(f"stale-{event_index}", Side.BUY, 99.0, 1)
            assert (
                risk.authorize_order(
                    stale_order,
                    inventory,
                    exchange.book.open_orders,
                    now,
                    market_data_timestamp,
                    equity,
                )
                is None
            )
