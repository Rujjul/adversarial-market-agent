import pytest

from src.config import load_config
from src.ui_status import build_status_payload


def test_status_inventory_and_pnl_reconcile_with_simulation() -> None:
    config = load_config()
    status = build_status_payload(config)

    assert status["inventory"] == status["agent_buy_volume"] - status["agent_sell_volume"]
    assert status["agent_volume"] == status["agent_buy_volume"] + status["agent_sell_volume"]
    assert status["agent_volume"] <= status["market_volume"]
    assert status["agent_fills"] <= status["trades"]
    assert status["pnl"] == pytest.approx(
        status["cash"]
        + status["inventory"] * status["mid"]
        - status["starting_cash"]
    )


def test_status_includes_open_order_exposure() -> None:
    status = build_status_payload(load_config())

    assert status["open_bid_volume"] >= 0
    assert status["open_ask_volume"] >= 0
    low_position = status["inventory"] - status["open_ask_volume"]
    high_position = status["inventory"] + status["open_bid_volume"]
    assert low_position <= status["inventory"] <= high_position
