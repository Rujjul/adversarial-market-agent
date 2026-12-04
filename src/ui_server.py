import json
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from src.backtest.event_loop import run_demo
from src.config import load_config


def serve_dashboard(host: str = "127.0.0.1", port: int = 8000) -> None:
    config = load_config()
    simulator, _, metrics = run_demo(config)
    snapshot = simulator.snapshot()
    status = {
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
    }
    html_path = Path(__file__).resolve().parents[1] / "public" / "index.html"
    html = html_path.read_bytes()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path == "/api/status":
                payload = json.dumps(status).encode("utf-8")
                content_type = "application/json"
            elif self.path == "/":
                payload = html
                content_type = "text/html; charset=utf-8"
            else:
                self.send_error(404)
                return

            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer((host, port), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    webbrowser.open(f"http://{host}:{port}")
    print(f"Market-making dashboard: http://{host}:{port}")
    print("Press Ctrl+C to stop")
    try:
        thread.join()
    except KeyboardInterrupt:
        server.shutdown()


if __name__ == "__main__":
    serve_dashboard()
