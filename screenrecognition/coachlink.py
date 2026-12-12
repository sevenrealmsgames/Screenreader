"""Shows the coach in a web browser and hands it the finished hands.

This is a tiny web server that only this PC can reach. It serves the coach's
page and the list of hands, and reads advice aloud when the page asks.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORT = 47823  # an uncommon number, so other programs are unlikely to use it


class CoachLink:
    def __init__(self, page, store, port=PORT, speaker=None):
        self._page, self._store = Path(page), store
        self._speaker = speaker
        link = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                link._answer(self)

            def do_POST(self):
                link._speak(self)

            def log_message(self, *args):
                pass

        try:
            self._server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        except OSError:  # something else uses that number, so take any free one
            self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        self._name = f"127.0.0.1:{self._server.server_port}"
        self.url = f"http://{self._name}/"

    def start(self):
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def stop(self):
        self._server.shutdown()
        self._server.server_close()

    def _answer(self, request):
        # A web page elsewhere could point its own address at this PC.
        # Checking the name it asked for keeps such pages out.
        if request.headers.get("Host") != self._name:
            return request.send_error(403)
        path = request.path.split("?")[0]
        if path == "/":
            kind, body = "text/html; charset=utf-8", self._page.read_bytes()
        elif path == "/hands.json":
            kind, body = "application/json", json.dumps(self._store.latest()).encode()
        elif path == "/voice.json":
            kind, body = "application/json", json.dumps(bool(self._speaker)).encode()
        else:
            return request.send_error(404)
        request.send_response(200)
        request.send_header("Content-Type", kind)
        request.send_header("Content-Length", str(len(body)))
        request.send_header("Cache-Control", "no-store")
        request.end_headers()
        request.wfile.write(body)

    def _speak(self, request):
        # Browsers don't let other websites send this header here, so only the
        # coach's own page can make this PC talk.
        if request.headers.get("Host") != self._name or not request.headers.get("X-Coach"):
            return request.send_error(403)
        if request.path != "/say" or not self._speaker:
            return request.send_error(404)
        try:
            size = int(request.headers.get("Content-Length", 0))
            if not 0 < size <= 4000:
                raise ValueError("wrong size")
            asked = json.loads(request.rfile.read(size))
            text, rate = asked["text"], float(asked.get("rate", 1))
            if not isinstance(text, str):
                raise TypeError("text expected")
        except (ValueError, TypeError, KeyError):
            return request.send_error(400)
        if asked.get("stop"):
            self._speaker.stop()
        if text:
            self._speaker.say(text, rate)
        request.send_response(204)
        request.end_headers()
