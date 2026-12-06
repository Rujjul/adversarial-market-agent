import json
from http.server import BaseHTTPRequestHandler

from src.config import load_config
from src.ui_status import build_status_payload


class handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        payload = json.dumps(build_status_payload(load_config())).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

