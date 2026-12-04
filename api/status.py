import json
from http.server import BaseHTTPRequestHandler

from src.backtest.event_loop import run_demo
from src.config import load_config


class handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        config = load_config()
        seed = int(config["seed"])
        tick_size = float(config["market"]["tick_size"])
        simulator, _, metrics = run_demo(seed, tick_size, 500)
        snapshot = simulator.snapshot()
        payload = json.dumps({
            "seed": seed,
            "events": metrics.events,
            "trades": metrics.trades,
            "mid": metrics.final_mid,
            "bid": snapshot.best_bid,
            "ask": snapshot.best_ask,
        }).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

