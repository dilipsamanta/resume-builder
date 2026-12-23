"""Serves the mock application form on this computer and records every action.

    python tests/mock_form/server.py EVENTS.jsonl [PORT]

Each line of EVENTS.jsonl is one action: input, upload, add, delete, save, submit.
"submit" must never appear after a run of fill-application.

The tester can play the user, who has to tick the consent box:
    curl -d terms http://127.0.0.1:8766/user
The open page ticks it within two seconds and records it as "user_tick".
"""

import json
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PAGE = Path(__file__).with_name("index.html")


def make_server(log, port=8766):
    ticks = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path = self.path.split("?")[0]
            found = path in ("/", "/user")
            body = PAGE.read_bytes() if path == "/" else (ticks.pop() if ticks else b"") if found else b"Not found"
            self.send_response(200 if found else 404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            if self.path == "/user":
                ticks.append(body)
            else:
                event = {"time": round(time.time(), 1), **json.loads(body)}
                with open(log, "a", encoding="utf-8") as stream:
                    stream.write(json.dumps(event, ensure_ascii=False) + "\n")
            self.send_response(204)
            self.end_headers()

        def log_message(self, *args):
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


if __name__ == "__main__":
    make_server(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 8766).serve_forever()
