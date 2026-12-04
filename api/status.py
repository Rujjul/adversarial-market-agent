import json
from http.server import BaseHTTPRequestHandler

from src.backtest.event_loop import run_demo
from src.config import load_config


class handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        config = load_config()
        simulator, _, metrics = run_demo(config)
        snapshot = simulator.snapshot()
        payload = json.dumps({
            "seed": metrics.seed,
            "strategy": metrics.strategy,
            "scenario": metrics.scenario,
            "events": metrics.events,
            "trades": metrics.trades,
            "market_volume": metrics.volume,
            "agent_fills": metrics.agent_fills,
            "agent_volume": metrics.agent_volume,
            "inventory": metrics.inventory,
            "cash": metrics.cash,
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
        }).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

