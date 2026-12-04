from src.exchange.simulator import Simulator
from src.models import Order, Side


def test_exchange_messages_share_logical_event_time() -> None:
    simulator = Simulator(tick_size=1.0)
    simulator.submit(Order("ask", Side.SELL, 101.0, 1))
    simulator.advance_time(0.25)
    trades = simulator.submit(Order("bid", Side.BUY, 101.0, 1))

    assert trades[0].timestamp == 0.25
    assert simulator.snapshot().timestamp == 0.25
