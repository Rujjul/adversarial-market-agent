import json
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

from src.backtest.event_loop import run_demo
from src.config import load_config


HTML = """<!doctype html>
<html><head><meta charset="utf-8"><title>M1 Market-Making Demo</title>
<style>
body{font-family:Segoe UI,Arial;background:#08111f;color:#dce7f5;margin:0}
main{max-width:980px;margin:auto;padding:36px}
.card{background:#111e31;border:1px solid #233a57;border-radius:12px;padding:20px;margin:12px 0}
.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}
.metric{font-size:28px;font-weight:700;color:#67d6a4}
small{color:#91a4bd}.book{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.bid{color:#67d6a4}.ask{color:#ff8a8a}table{width:100%;border-collapse:collapse}
td,th{text-align:left;padding:8px;border-bottom:1px solid #233a57}
</style></head><body><main>
<h1>M1 — Deterministic Market Simulator</h1>
<div id="status" class="card">Loading run...</div>
<div class="grid">
<div class="card"><small>Seed</small><div id="seed" class="metric">-</div></div>
<div class="card"><small>Events</small><div id="events" class="metric">-</div></div>
<div class="card"><small>Trades</small><div id="trades" class="metric">-</div></div>
<div class="card"><small>Final mid</small><div id="mid" class="metric">-</div></div>
</div>
<div class="book">
<div class="card"><h2 class="bid">Best bid</h2><div id="bid" class="metric">-</div></div>
<div class="card"><h2 class="ask">Best ask</h2><div id="ask" class="metric">-</div></div>
</div>
</main><script>
fetch('/api/status').then(r=>r.json()).then(d=>{
document.getElementById('status').textContent='Simulated successfully with the seeded noise trader';
for(const k of ['seed','events','trades','mid'])document.getElementById(k).textContent=d[k];
document.getElementById('bid').textContent=d.bid ?? '-';
document.getElementById('ask').textContent=d.ask ?? '-';
});
</script></body></html>"""


def serve_dashboard(host: str = "127.0.0.1", port: int = 8000) -> None:
    config = load_config()
    seed = int(config["seed"])
    tick_size = float(config["market"]["tick_size"])
    simulator, _, metrics = run_demo(seed, tick_size, 500)
    snapshot = simulator.snapshot()

    status = {
        "seed": seed,
        "events": metrics.events,
        "trades": metrics.trades,
        "mid": metrics.final_mid,
        "bid": snapshot.best_bid,
        "ask": snapshot.best_ask,
    }

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path == "/api/status":
                payload = json.dumps(status).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return
            payload = HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer((host, port), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    webbrowser.open(f"http://{host}:{port}")
    print(f"M1 dashboard: http://{host}:{port}")
    print("Press Ctrl+C to stop")
    try:
        thread.join()
    except KeyboardInterrupt:
        server.shutdown()


if __name__ == "__main__":
    serve_dashboard()
