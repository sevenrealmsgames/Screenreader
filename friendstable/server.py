"""Lets friends play at the table from their web browsers.

It starts out reachable from this PC only. open_wifi() lets others on the same
network in, and they need the code that's part of the link.
"""

import json
import secrets
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .game import Refused, Table

PORT = 47824
PAGE = Path(__file__).with_name("page.html")
WRONG_CODES = 8  # this many wrong codes in a minute, and joining pauses


def wifi_address():
    """This PC's address on the local network, or None."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.0.2.1", 9))  # picks a route; nothing is sent
            address = probe.getsockname()[0]
        except OSError:
            return None
    return None if address.startswith("127.") else address


class FriendsServer:
    wait_seconds = 20

    def __init__(self, port=PORT, speaker=None, table=None):
        self.table = table or Table()
        self.table.auto = True
        self._speaker = speaker
        self._changed = threading.Condition()
        self._stopping = False
        self._wrong = []
        self._code = None
        self._wifi = None
        self.wifi_url = None
        self._local = self._listen("127.0.0.1", port)
        self.url = f"http://127.0.0.1:{self._local.server_port}/"

    def _listen(self, address, port):
        outer = self

        class Handler(BaseHTTPRequestHandler):
            timeout = 60

            def do_GET(self):
                outer._get(self)

            def do_POST(self):
                outer._post(self)

            def log_message(self, *args):
                pass

        try:
            server = ThreadingHTTPServer((address, port), Handler)
        except OSError:
            server = ThreadingHTTPServer((address, 0), Handler)
        server.daemon_threads = True
        server.handle_error = lambda *_: None  # someone closed their page mid-answer
        server.name = f"{address}:{server.server_port}"
        return server

    def start(self):
        threading.Thread(target=self._local.serve_forever, daemon=True).start()
        threading.Thread(target=self._run, daemon=True).start()

    def stop(self):
        self._stopping = True
        self.close_wifi()
        self._local.shutdown()
        self._local.server_close()

    def open_wifi(self, address=None):
        """Let people on the same network join. Returns the link to share, or None."""
        address = address or wifi_address()
        if not address or self._wifi:
            return self.wifi_url
        self._wifi = self._listen(address, PORT + 1)
        self._code = "".join(secrets.choice("23456789abcdefghjkmnpqrstuvwxyz") for _ in range(6))
        threading.Thread(target=self._wifi.serve_forever, daemon=True).start()
        self.wifi_url = f"http://{self._wifi.name}/?code={self._code}"
        return self.wifi_url

    def close_wifi(self):
        if self._wifi:
            self._wifi.shutdown()
            self._wifi.server_close()
        self._wifi = self.wifi_url = self._code = None

    def _run(self):
        while not self._stopping:
            with self._changed:
                before = self.table.version
                self.table.tick()
                if self.table.version != before:
                    self._changed.notify_all()
            time.sleep(.1)

    # --- answering browsers

    def _allowed(self, request):
        # Asking for any other name means some website is trying to reach in.
        return request.headers.get("Host") == request.server.name

    @staticmethod
    def _send(request, status, data, kind="application/json"):
        body = data if isinstance(data, bytes) else json.dumps(data).encode()
        request.send_response(status)
        for header, value in (
                ("Content-Type", kind), ("Content-Length", str(len(body))),
                ("Cache-Control", "no-store"), ("X-Frame-Options", "DENY"),
                ("Referrer-Policy", "no-referrer"),
                ("Content-Security-Policy", "default-src 'self' 'unsafe-inline'")):
            request.send_header(header, value)
        request.end_headers()
        request.wfile.write(body)

    def _get(self, request):
        if not self._allowed(request):
            return request.send_error(403)
        where = urlparse(request.path)
        if where.path == "/":
            return self._send(request, 200, PAGE.read_bytes(), "text/html; charset=utf-8")
        if where.path != "/api/state":
            return request.send_error(404)
        since = parse_qs(where.query).get("since", [""])[0]
        with self._changed:
            self._changed.wait_for(
                lambda: self._stopping or str(self.table.version) != since, self.wait_seconds)
            view = self.table.view(request.headers.get("X-Seat"))
        local = request.server is self._local
        view["pc_voice"] = bool(self._speaker) and local
        view["wifi"] = self.wifi_url if local else None
        self._send(request, 200, view)

    def _post(self, request):
        # Browsers don't let other websites send this header here.
        if not self._allowed(request) or not request.headers.get("X-Table"):
            return request.send_error(403)
        try:
            size = int(request.headers.get("Content-Length", 0))
            if not 0 < size <= 2000:
                raise ValueError("wrong size")
            asked = json.loads(request.rfile.read(size))
            if not isinstance(asked, dict):
                raise ValueError("not an object")
        except ValueError:
            return request.send_error(400)
        seat, table = request.headers.get("X-Seat"), self.table
        local = request.server is self._local
        what = request.path.removeprefix("/api/")
        if what == "say" and local and self._speaker:
            return self._say(request, asked)
        actions = {
            "join": lambda: {"seat": self._join(asked, local)},
            "deal": lambda: table.deal(seat),
            "act": lambda: table.act(seat, asked.get("move"), asked.get("to")),
            "go": lambda: table.go(seat),
            "hold": lambda: table.hold(seat),
            "reading": lambda: table.reading(seat, bool(asked.get("done"))),
            "help": lambda: table.help(seat, bool(asked.get("on")), asked.get("wait", 12),
                                       bool(asked.get("vary", True)),
                                       bool(asked.get("ask_all_in")),
                                       bool(asked.get("fun")),
                                       bool(asked.get("careful", True))),
            "auto": lambda: table.deal_by_itself(seat, bool(asked.get("on"))),
            "listening": lambda: table.listening(seat, bool(asked.get("on"))),
            "blinds": lambda: table.change_blinds(seat, 1 if asked.get("up") else -1),
            "rising": lambda: table.raise_blinds(seat, bool(asked.get("on"))),
            "computer": lambda: table.add_computer(seat),
            "fewer": lambda: table.remove_computer(seat),
            "leave": lambda: table.leave(seat),
        }
        if what not in actions:
            return request.send_error(404)
        try:
            with self._changed:
                result = actions[what]()
                self._changed.notify_all()
        except Refused as reason:
            return self._send(request, 409, {"error": str(reason)})
        self._send(request, 200, result or {})

    def _join(self, asked, local):
        if not local:
            now = time.monotonic()
            self._wrong = [t for t in self._wrong if now - t < 60]
            if len(self._wrong) >= WRONG_CODES:
                raise Refused("Too many wrong codes. Please wait a minute.")
            if not secrets.compare_digest(str(asked.get("code") or "").encode(),
                                          (self._code or "-").encode()):
                self._wrong.append(now)
                raise Refused("That link's code isn't right. Ask for the link again.")
        return self.table.join(asked.get("name"))

    def _say(self, request, asked):
        text, rate = asked.get("text", ""), asked.get("rate", 1)
        if not isinstance(text, str) or not isinstance(rate, (int, float)):
            return request.send_error(400)
        if asked.get("stop"):
            self._speaker.stop()
        if text:
            self._speaker.say(text, rate)
        self._send(request, 200, {})
