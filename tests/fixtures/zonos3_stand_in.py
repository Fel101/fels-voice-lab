"""Stands in for zonos3-server in tests/test_zonos3.py: the same start line, key, routes and headers, with a tone for speech.

It writes each request it gets, as a line of JSON, to the file named by its first argument.
"""

import io
import json
import os
import sys
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np

RATE = 44100


def clip(text):
    """0.8 s of tone for the text, then, when it says STRAY, a pause of 0.4 s and 0.3 s more of tone."""
    parts = [np.sin(np.arange(int(0.8 * RATE)) * 0.05), np.zeros(int(0.3 * RATE))]
    if "STRAY" in text:
        parts += [np.zeros(int(0.1 * RATE)), np.sin(np.arange(int(0.3 * RATE)) * 0.05), np.zeros(int(0.05 * RATE))]
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes((np.concatenate(parts) * 9000).astype("<i2").tobytes())
    return buffer.getvalue()


class Handler(BaseHTTPRequestHandler):
    speakers = 0

    def log_message(self, *_args):
        pass

    def answer(self, status, body, headers=()):
        self.send_response(status)
        for name, value in (*headers, ("Content-Length", str(len(body)))):
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def handle_one(self, body):
        with open(sys.argv[1], "a", encoding="utf-8") as log:
            log.write(json.dumps({"pid": os.getpid(), "path": self.path, "body": body}) + "\n")
        if self.headers.get("Authorization") != f"Bearer {os.environ['ZONOS3_ACCESS_TOKEN']}":
            return self.answer(403, b'{"detail": "no key"}')
        if self.path == "/v2/speakers":
            type(self).speakers += 1
            return self.answer(200, json.dumps({"id": f"s{self.speakers}"}).encode())
        if self.path.endswith("/embedding"):
            return self.answer(200, json.dumps({"embedding": [0.5] * 192}).encode())
        if "REFUSE" in body["text"]:
            return self.answer(400, b'{"detail": "text is too long"}')
        if "CRASH" in body["text"]:
            os._exit(7)
        return self.answer(200, clip(body["text"]), [("X-Text-Read-Seconds", "0.75")])

    def do_GET(self):
        self.handle_one(None)

    def do_POST(self):
        self.handle_one(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))


server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
print("loading the model", file=sys.stderr, flush=True)
print(f"listening on http://127.0.0.1:{server.server_port}", file=sys.stderr, flush=True)
server.serve_forever()
