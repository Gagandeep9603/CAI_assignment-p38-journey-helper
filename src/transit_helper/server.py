"""Minimal web server: JSON chat API + a single-page chat UI.

Built on the standard-library http.server so the demo runs with no extra
installs. Endpoints:
    GET  /                    chat page
    GET  /api/health          status and NLU engine
    POST /api/chat            {"user_id", "session_id", "message"} -> reply
    POST /api/session         -> {"session_id"}
    GET  /api/memory?user_id= -> long-term profile
"""
from __future__ import annotations

import argparse
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .clock import parse_clock_arg
from .config import get_settings
from .dialogue.orchestrator import Orchestrator

WEB_DIR = Path(__file__).parent / "web"
MAX_BODY = 8_000


def make_handler(bot: Orchestrator):
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, payload, content_type="application/json"):
            body = payload if isinstance(payload, bytes) else json.dumps(payload, default=str).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, fmt, *args):  # quieter console
            pass

        def do_GET(self):
            url = urlparse(self.path)
            if url.path in ("/", "/index.html"):
                return self._send(200, (WEB_DIR / "index.html").read_bytes(), "text/html; charset=utf-8")
            if url.path == "/api/health":
                return self._send(200, {"status": "ok", "nlu": bot.nlu.mode, "city": bot.network.city})
            if url.path == "/api/memory":
                user = parse_qs(url.query).get("user_id", ["guest"])[0]
                profile = bot.store.get_profile(user)
                places = {k: bot.network.stop_name(v) for k, v in profile["places"].items()}
                return self._send(200, {"places": places, "prefs": profile["prefs"]})
            self._send(404, {"error": "not found"})

        def do_POST(self):
            url = urlparse(self.path)
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                return self._send(413, {"error": "request too large"})
            try:
                data = json.loads(self.rfile.read(length) or b"{}")
            except json.JSONDecodeError:
                return self._send(400, {"error": "invalid JSON"})
            if url.path == "/api/session":
                return self._send(200, {"session_id": bot.new_session_id()})
            if url.path == "/api/chat":
                message = data.get("message")
                if not isinstance(message, str):
                    return self._send(400, {"error": "'message' must be a string"})
                session = str(data.get("session_id") or bot.new_session_id())[:40]
                with lock:
                    reply = bot.handle(str(data.get("user_id") or "guest"), session, message)
                reply["session_id"] = session
                return self._send(200, reply)
            self._send(404, {"error": "not found"})

    return Handler


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Public Transport Journey Helper - web UI")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--now", default=None, help='fixed clock "YYYY-MM-DD HH:MM"')
    ap.add_argument("--nlu", choices=["auto", "gemini", "rules"], default=None)
    args = ap.parse_args(argv)
    overrides = {"nlu_mode": args.nlu} if args.nlu else {}
    bot = Orchestrator(settings=get_settings(**overrides), clock=parse_clock_arg(args.now))
    server = ThreadingHTTPServer((args.host, args.port), make_handler(bot))
    print(f"Journey Helper running on http://{args.host}:{args.port}  (NLU: {bot.nlu.mode})  Ctrl+C to stop")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
