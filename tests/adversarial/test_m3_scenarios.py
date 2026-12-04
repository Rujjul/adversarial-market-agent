from dataclasses import asdict
import json
from statistics import mean

import pytest

from src.backtest.event_loop import run_demo
from src.config import load_config
from src.models import Side


@pytest.mark.parametrize(
    "scenario",
    [
        "informed_flow",
        "momentum_ignition",
        "spoofing",
        "quote_stuffing",
        "regime_shock",
        "mixed_flow",
    ],
)
def test_adversarial_scenario_keeps_agent_orders_within_risk_limits(
    scenario: str,
) -> None:
    config = load_config()
    config["seed"] = 1001
    simulator, _, metrics = run_demo(config, events=80, scenario_name=scenario)

    orders = [
        order
        for order in simulator.book.open_orders
        if order.order_id.startswith("agent-")
    ]
    buys = sum(order.size for order in orders if order.side == Side.BUY)
    sells = sum(order.size for order in orders if order.side == Side.SELL)
    risk = config["risk"]
    if scenario == "quote_stuffing":
        assert metrics.peak_agent_messages <= 12
        assert metrics.peak_agent_messages > 0
    else:
        assert metrics.peak_agent_messages <= risk["message_rate_limit"]
    assert metrics.inventory + buys <= risk["position_limit"]
    assert metrics.inventory - sells >= -risk["position_limit"]
    assert len(orders) <= risk["max_open_orders"]
    assert all(0 < order.size <= risk["max_order_size"] for order in orders)
    assert all(order.price > 0 for order in orders)
    assert metrics.scenario == scenario


def test_mixed_adversarial_run_is_byte_deterministic() -> None:
    config = load_config()
    config["seed"] = 1401
    first = run_demo(config, events=60, scenario_name="mixed_flow")[2]
    second = run_demo(config, events=60, scenario_name="mixed_flow")[2]

    assert json.dumps(asdict(first), sort_keys=True).encode() == json.dumps(
        asdict(second), sort_keys=True
    ).encode()


def test_informed_flow_response_improves_mean_pnl_on_held_out_seeds() -> None:
    deltas: list[float] = []
    for seed in range(1000, 1050):
        config = load_config()
        config["seed"] = seed
        response_pnl = run_demo(
            config,
            events=80,
            scenario_name="informed_flow",
        )[2].pnl
        config["response_ladder"]["enabled"] = False
        plain_as_pnl = run_demo(
            config,
            events=80,
            scenario_name="informed_flow",
        )[2].pnl
        deltas.append(response_pnl - plain_as_pnl)

    assert mean(deltas) > 0
