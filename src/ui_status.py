from typing import Any

from src.backtest.event_loop import run_demo
from src.models import Side


def build_status_payload(config: dict[str, Any]) -> dict[str, Any]:
    simulator, trades, metrics = run_demo(config)
    snapshot = simulator.snapshot()
    agent_buy_volume = sum(
        trade.size for trade in trades if trade.buy_order_id.startswith("agent-")
    )
    agent_sell_volume = sum(
        trade.size for trade in trades if trade.sell_order_id.startswith("agent-")
    )
    open_agent_orders = tuple(
        order
        for order in simulator.book.open_orders
        if order.order_id.startswith("agent-")
    )

    return {
        "seed": metrics.seed,
        "strategy": metrics.strategy,
        "scenario": metrics.scenario,
        "events": metrics.events,
        "trades": metrics.trades,
        "market_volume": metrics.volume,
        "agent_fills": metrics.agent_fills,
        "agent_volume": metrics.agent_volume,
        "agent_buy_volume": agent_buy_volume,
        "agent_sell_volume": agent_sell_volume,
        "open_bid_volume": sum(
            order.size for order in open_agent_orders if order.side == Side.BUY
        ),
        "open_ask_volume": sum(
            order.size for order in open_agent_orders if order.side == Side.SELL
        ),
        "inventory": metrics.inventory,
        "cash": metrics.cash,
        "starting_cash": float(config["market"]["starting_cash"]),
        "pnl": metrics.pnl,
        "realized_pnl": metrics.realized_pnl,
        "mid": metrics.final_mid,
        "toxicity": metrics.toxicity,
        "order_flow_imbalance": metrics.order_flow_imbalance,
        "trade_sign_imbalance": metrics.trade_sign_imbalance,
        "vpin": metrics.vpin,
        "volatility": metrics.volatility,
        "markout_averages": metrics.markout_averages,
        "peak_agent_messages": metrics.peak_agent_messages,
        "bid": snapshot.best_bid,
        "ask": snapshot.best_ask,
    }
