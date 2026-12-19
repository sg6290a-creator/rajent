import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


class MapServer:
    def __init__(self, port):
        self.latest = {}
        self.lock = threading.Lock()
        page = Path(__file__).with_name("map.html").read_bytes()
        expected = f"127.0.0.1:{port}"

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(handler):
                if handler.headers.get("Host") != expected:
                    return handler.send_error(403)
                if handler.path == "/":
                    body, mime = page, "text/html"
                elif handler.path == "/api/nodes":
                    with self.lock:
                        body = b"[" + b",".join(self.latest.values()) + b"]"
                    mime = "application/json"
                else:
                    return handler.send_error(404)
                handler.send_response(200)
                handler.send_header("Content-Type", mime+"; charset=utf-8")
                handler.send_header("Cache-Control", "no-store")
                handler.send_header("X-Content-Type-Options", "nosniff")
                handler.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'")
                handler.send_header("Content-Length", str(len(body)))
                handler.end_headers()
                handler.wfile.write(body)

        self.http = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def publish(self, record, data):
        key = record.get("host") or record["node"]["encapId"]
        with self.lock:
            self.latest[key] = data.encode()
