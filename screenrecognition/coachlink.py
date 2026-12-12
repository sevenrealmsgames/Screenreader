"""Shows the coach in a web browser and hands it the finished hands.

This is a tiny web server that only this PC can reach. It serves two things,
the coach's page and the list of hands, and nothing else.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORT = 47823  # an uncommon number, so other programs are unlikely to use it


class CoachLink:
    def __init__(self, page, store, port=PORT):
        self._page, self._store = Path(page), store
        link = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                link._answer(self)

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
        else:
            return request.send_error(404)
        request.send_response(200)
        request.send_header("Content-Type", kind)
        request.send_header("Content-Length", str(len(body)))
        request.send_header("Cache-Control", "no-store")
        request.end_headers()
        request.wfile.write(body)
