"""정적 파일과 실시간 스트림(SSE, /events)을 내보내는 작은 서버."""
import json
import queue
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from dashboard.hub import Hub

STATIC = Path(__file__).resolve().parent.parent / "static"
# 여기 적힌 파일만 내보낸다.
FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}
PING_S = 2.0


def make_server(address: tuple[str, int], hub: Hub, info: dict) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if path == "/events":
                self._stream()
            elif path in FILES:
                name, content_type = FILES[path]
                body = (STATIC / name).read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_error(404)

        def _stream(self):
            subscriber, snapshot = hub.subscribe()
            try:
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                self._event("snapshot", {**info, **snapshot})
                while hub.is_subscribed(subscriber):
                    try:
                        self._event(*subscriber.get(timeout=PING_S))
                    except queue.Empty:
                        self._event("ping", {})
            except OSError:
                pass  # 브라우저가 창을 닫음
            finally:
                hub.unsubscribe(subscriber)

        def _event(self, name: str, payload: dict):
            # now: 브라우저 시계가 틀려도 "몇 초 전"을 맞게 계산하려고 함께 보낸다.
            data = json.dumps({**payload, "now": int(time.time() * 1000)}, ensure_ascii=False, allow_nan=False)
            self.wfile.write(f"event: {name}\ndata: {data}\n\n".encode())
            self.wfile.flush()

        def log_message(self, format, *args):
            pass

    server = ThreadingHTTPServer(address, Handler)
    server.daemon_threads = True
    return server
