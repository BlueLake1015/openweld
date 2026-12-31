"""Operator screen: a small web page served on this computer only.

    openweld screen --simulate                  simulated machine, in real time
    openweld screen --supervisor /dev/ttyACM0   real machine, LinuxCNC must be running

The page asks for the state five times a second. It cannot do anything the
supervisor and the safety relay do not allow.
"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import json
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .runner import Runner
from .station import SimStation

PAGE = Path(__file__).with_name("screen.html")


class Screen(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, runner: Runner, jobs: Path, port: int = 8080):
        self.runner, self.jobs = runner, Path(jobs).resolve()
        self.token = secrets.token_hex(16)  # other web pages in the same browser must not control the machine
        super().__init__(("127.0.0.1", port), Handler)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}/"

    def job_files(self) -> list[str]:
        return sorted(p.name for p in self.jobs.glob("*.yaml"))

    def do(self, d: dict) -> None:
        r, action = self.runner, d.get("action")
        if action == "load":
            if d.get("file") not in self.job_files():
                raise ValueError("unknown job file")
            r.load(self.jobs / d["file"])
        elif action == "start":
            r.start(str(d.get("mode")), str(d.get("name", ""))[:80], d.get("qualified") is True)
        elif action == "stop":
            r.stop()
        elif action == "answer":
            if not r.answer(int(d.get("number", -1)), d.get("yes") is True):
                raise RuntimeError("that question is no longer open")
        elif action in ("switch_on", "home", "reset", "lift"):
            r.action(action)
        elif action == "switch" and isinstance(r.station, SimStation):
            r.station.set_switch(str(d.get("name")), d.get("good") is True)
        elif action == "break" and isinstance(r.station, SimStation) and r.station.cell:
            r.station.cell.fail(str(d.get("kind")), -1e9)
        else:
            raise ValueError("unknown action")


class Handler(BaseHTTPRequestHandler):
    server: Screen
    protocol_version = "HTTP/1.1"

    def log_message(self, *args) -> None:
        pass

    def _send(self, code: int, body: bytes, kind: str = "application/json") -> None:
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data, code: int = 200) -> None:
        self._send(code, json.dumps(data, default=float).encode())

    def _local(self) -> bool:
        port = self.server.server_address[1]
        return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def do_GET(self) -> None:
        if not self._local():
            return self._json({"error": "only from this computer"}, 403)
        if self.path == "/":
            return self._send(200, PAGE.read_text().replace("%TOKEN%", self.server.token).encode(), "text/html")
        if self.path == "/state":
            try:
                state = self.server.runner.snapshot()
            except Exception as e:  # noqa: BLE001 - the operator must see it
                return self._json({"error": f"{type(e).__name__}: {e}"}, 500)
            state["jobs"] = self.server.job_files()
            if isinstance(self.server.runner.station, SimStation):
                state["switches"] = self.server.runner.station.switches
            return self._json(state)
        return self._json({"error": "not found"}, 404)

    def do_POST(self) -> None:
        size = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(min(size, 10000))
        if not self._local() or not secrets.compare_digest(self.headers.get("X-Token", ""), self.server.token):
            return self._json({"error": "reload the page"}, 403)
        try:
            self.server.do(json.loads(body))
        except (ValueError, TypeError, RuntimeError, OSError, KeyError) as e:
            return self._json({"error": str(e)}, 409)
        return self._json({"ok": True})
