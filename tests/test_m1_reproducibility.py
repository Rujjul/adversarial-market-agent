import json
from dataclasses import asdict

from src.backtest.event_loop import run_demo
from src.config import load_config
from src.models import Side


def test_repeated_demo_seed_is_identical() -> None:
    config = load_config()
    config["seed"] = 1234
    first = run_demo(config, events=100)[2]
    second = run_demo(config, events=100)[2]

    assert json.dumps(asdict(first), sort_keys=True).encode() == json.dumps(
        asdict(second), sort_keys=True
    ).encode()


def test_demo_has_two_sided_seeded_book() -> None:
    config = load_config()
    config["seed"] = 7
    config["strategy"]["model"] = "fixed_spread"
    simulator, _, metrics = run_demo(config, events=100)
    snapshot = simulator.snapshot()

    assert snapshot.best_bid is not None
    assert snapshot.best_ask is not None
    assert snapshot.best_bid < snapshot.best_ask
    assert metrics.agent_fills > 0
    assert abs(metrics.inventory) <= config["risk"]["position_limit"]
    agent_orders = [
        order
        for order in simulator.book.open_orders
        if order.order_id.startswith("agent-")
    ]
    resting_buys = sum(order.size for order in agent_orders if order.side == Side.BUY)
    resting_sells = sum(order.size for order in agent_orders if order.side == Side.SELL)
    assert metrics.inventory + resting_buys <= config["risk"]["position_limit"]
    assert metrics.inventory - resting_sells >= -config["risk"]["position_limit"]
    assert all(order.size <= config["risk"]["max_order_size"] for order in agent_orders)


def test_as_demo_records_agent_fills_and_obeys_position_limit() -> None:
    config = load_config()
    simulator, _, metrics = run_demo(config)
    agent_orders = [
        order
        for order in simulator.book.open_orders
        if order.order_id.startswith("agent-")
    ]
    resting_buys = sum(order.size for order in agent_orders if order.side == Side.BUY)
    resting_sells = sum(order.size for order in agent_orders if order.side == Side.SELL)

    assert metrics.agent_fills > 0
    assert metrics.inventory + resting_buys <= config["risk"]["position_limit"]
    assert metrics.inventory - resting_sells >= -config["risk"]["position_limit"]


def test_marked_pnl_matches_cash_and_inventory() -> None:
    config = load_config()
    simulator, _, metrics = run_demo(config, events=100)
    snapshot = simulator.snapshot()
    assert snapshot.best_bid is not None
    assert snapshot.best_ask is not None
    mark = (snapshot.best_bid + snapshot.best_ask) / 2
    expected_pnl = metrics.cash + metrics.inventory * mark - config["market"]["starting_cash"]

    assert metrics.pnl == expected_pnl
