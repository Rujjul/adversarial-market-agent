import json
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from src.config import load_config
from src.ui_status import build_status_payload


def serve_dashboard(host: str = "127.0.0.1", port: int = 8000) -> None:
    status = build_status_payload(load_config())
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
