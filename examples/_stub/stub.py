# Copyright 2026 Autessa, Inc.
# SPDX-License-Identifier: Apache-2.0
"""A local stand-in for the Autessa API and the Anthropic Messages API, for mock runs.

    python examples/_stub/stub.py            # listens on http://127.0.0.1:8787

Point an example at it with:

    AUTESSA_BASE_URL=http://127.0.0.1:8787
    ANTHROPIC_BASE_URL=http://127.0.0.1:8787
    AUTESSA_API_KEY=stub-key:stub-secret   ANTHROPIC_API_KEY=stub

It answers with the documented response shapes and simple, predictable rules (see areas/*.py), and
logs one line per request. Python standard library only; nothing leaves your machine.

Extra endpoints for tests: GET /_stub/calls (every request so far), POST /_stub/reset.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))

from areas import agents, anthropic, cards, deploy, evals, firewall, phone, rag, redact, synth, tools  # noqa: E402
from common import Reply, Request, parse_query  # noqa: E402

ROUTES = []
for module in (firewall, redact, rag, tools, evals, deploy, phone, agents, synth, cards, anthropic):
    for method, pattern, fn in module.ROUTES:
        ROUTES.append((method, re.compile(f"^{pattern}/?$"), fn))

CALLS: list[dict] = []
_calls_lock = threading.Lock()
QUIET = os.environ.get("STUB_QUIET") == "1"


def _route(method: str, path: str):
    for m, rx, fn in ROUTES:
        if m == method:
            match = rx.match(path)
            if match:
                return fn, match.groupdict()
    return None, {}


class Handler(BaseHTTPRequestHandler):
    server_version = "autessa-stub/1.0"

    def log_message(self, fmt, *args):  # silence the default access log; we print our own line
        pass

    def _handle(self):
        parts = urlsplit(self.path)
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        if not length and self.headers.get("Transfer-Encoding", "").lower() == "chunked":
            body = self._read_chunked()
        headers = {k.lower(): v for k, v in self.headers.items()}
        host = self.headers.get("Host") or f"127.0.0.1:{self.server.server_port}"
        req = Request(self.command, parts.path, parse_query(parts.query), headers, body, base_url=f"http://{host}")

        if parts.path == "/_stub/calls":
            return self._send(Reply(200, CALLS))
        if parts.path == "/_stub/reset" and self.command == "POST":
            with _calls_lock:
                CALLS.clear()
            return self._send(Reply(200, {"ok": True}))
        if parts.path in ("/", "/_stub/health"):
            return self._send(Reply(200, {"ok": True, "stub": "autessa-examples"}))

        is_autessa = parts.path.startswith("/clients/")
        if is_autessa:
            auth = headers.get("authorization", "")
            if not auth:
                return self._send(Reply(401, {"errors": ["Invalid API Key"]}, note="no Authorization header"), req)
            if auth.lower().startswith("bearer "):
                return self._send(Reply(401, {"errors": ["Invalid API Key"]}, note="Authorization must not use Bearer"), req)

        fn, params = _route(self.command, parts.path)
        if fn is None:
            return self._send(Reply(404, {"error": {"code": "NOT_FOUND", "message": f"The stub has no route for {self.command} {parts.path}."}}, note="no route"), req)
        req.params = params
        try:
            reply = fn(req)
        except Exception as exc:  # noqa: BLE001 - a stub bug should show up as a 500, not kill the server
            reply = Reply(500, {"error": {"code": "STUB_ERROR", "message": repr(exc)}}, note=f"stub error {exc!r}")
        self._send(reply, req)

    def _read_chunked(self) -> bytes:
        out = b""
        while True:
            size = int(self.rfile.readline().strip() or b"0", 16)
            if size == 0:
                self.rfile.readline()
                return out
            out += self.rfile.read(size)
            self.rfile.readline()

    def _send(self, reply: Reply, req: Request | None = None):
        body = reply.body
        if req is not None and not req.path.startswith("/_stub/files"):
            with _calls_lock:
                CALLS.append({"method": req.method, "path": req.path, "status": reply.status, "note": reply.note})
            if not QUIET:
                who = "anthropic" if req.path.startswith(("/v1/", "/messages")) else "autessa  "
                note = f"  {reply.note}" if reply.note else ""
                print(f"[stub {who}] {req.method:4} {req.path} -> {reply.status}{note}", flush=True)
        if hasattr(body, "__next__"):  # a generator: server-sent events
            self.send_response(reply.status)
            self.send_header("Content-Type", reply.content_type or "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "close")
            self.end_headers()
            for chunk in body:
                self.wfile.write(chunk)
                self.wfile.flush()
            self.close_connection = True
            return
        if isinstance(body, (dict, list)) or body is None:
            data = json.dumps(body if body is not None else {}).encode()
            ctype = "application/json"
        elif isinstance(body, str):
            data, ctype = body.encode(), "text/plain; charset=utf-8"
        else:
            data, ctype = body, "application/octet-stream"
        self.send_response(reply.status)
        self.send_header("Content-Type", reply.content_type or ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Request-Id", f"req_stub_{len(CALLS)}")
        for k, v in reply.headers.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = _handle


def serve(host: str = "127.0.0.1", port: int = 8787) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    return server


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default=os.environ.get("STUB_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("STUB_PORT", "8787")))
    args = parser.parse_args()
    server = serve(args.host, args.port)
    print(f"[stub] Autessa + Anthropic stub on http://{args.host}:{server.server_port}  (Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
