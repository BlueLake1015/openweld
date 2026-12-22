"""Read-only local tracking observer. Consume one shadow pass from stdin."""

import argparse
import csv
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from openweld.tracking.metric import scalar
from openweld.tracking.shadow import read_baseline
from tools.shadow_motion import inputs

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/results/bench"
SHADOW = OUT.parent / "shadow"


def event_row(event):
    row = [event["id"], event["exposure_id"], str(event["capture_ns"]), event["processed_ms"]]
    target = event["target"]
    if target is None:
        return row
    for field in ("baseline_yz_mm", "measured_yz_mm", "target_yz_mm"):
        y, z = map(scalar, target[field])
        if not (285 <= y <= 295 and 95 <= z <= 105):
            raise ValueError("outside observation range")
        row.extend([y, z])
    row.append(scalar(target["margin_s"]))
    return row


class Feed:
    def __init__(self, reference):
        self.lock = threading.Lock()
        self.status = "Waiting"
        self.last = None
        self.rows = []
        self.reference = reference

    def consume(self, stream):
        records = []
        lines = inputs(self.reference, iter(records))
        try:
            next(lines)
            for raw in stream:
                if len(raw) > 16384 or len(records) >= 95:
                    raise ValueError("bad input length")
                event = json.loads(raw)
                records.append(event)
                next(lines)
                row = event_row(event)
                with self.lock:
                    self.rows.append(row)
                    self.last = time.monotonic()
                    self.status = "Receiving"
            if len(records) != 95 or next(lines, None) is not None:
                raise ValueError("incomplete")
        except (ValueError, TypeError, KeyError, OverflowError, StopIteration, OSError):
            with self.lock:
                self.status = "Rejected"
            return
        with self.lock:
            self.status = "Complete"

    def snapshot(self):
        with self.lock:
            state = self.status
            if state == "Receiving" and time.monotonic() - self.last > 0.5:
                state = "Stale"
            return {"status": state, "rows": list(self.rows)}


def page(reference, record=None):
    with (OUT / "process.csv").open() as f:
        trials = [list(map(int, r)) for r in list(csv.reader(f))[1:]]
    config = {
        "process": trials,
        "joint": reference["joint"],
        "lead": reference["lead_mm"],
        "sample": record,
    }
    template = Path(__file__).with_name("bench.html").read_text()
    return template.replace(
        "__PAYLOAD__", json.dumps(config, allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")
    )


def standalone():
    ref = read_baseline(SHADOW / "scan.json.gz")
    feed = Feed(ref)
    with (SHADOW / "follow.jsonl").open() as f:
        feed.consume(f)
    snap = feed.snapshot()
    if snap["status"] != "Complete":
        raise ValueError("example failed validation")
    return page(ref, snap)


def server(feed, port):
    html = page(feed.reference).encode()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                return self.send_error(403)
            if self.path == "/":
                body = html
                kind = "text/html; charset=utf-8"
            elif self.path == "/events":
                body = json.dumps(feed.snapshot(), allow_nan=False).encode()
                kind = "application/json"
            else:
                return self.send_error(404)
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    cmd = p.add_mutually_exclusive_group(required=True)
    cmd.add_argument("--baseline", type=Path)
    cmd.add_argument("--build", action="store_true")
    p.add_argument("--port", type=int, default=8790)
    args = p.parse_args()
    if args.build:
        (OUT / "station.html").write_text(standalone())
    else:
        feed = Feed(read_baseline(args.baseline))
        with server(feed, args.port) as http:
            threading.Thread(target=feed.consume, args=(sys.stdin,), daemon=True).start()
            print(
                f"Observation only at http://127.0.0.1:{http.server_port}/", file=sys.stderr, flush=True
            )
            try:
                http.serve_forever()
            except KeyboardInterrupt:
                pass
