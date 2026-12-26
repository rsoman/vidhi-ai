"""Trial door: the only way out of the box. Adds the sign-in outside the box.

Logs are public: only method, path, status and the NAMES of fields are printed, never a value of a
header or a body.
"""

import http.client
import json
import os
import socket
import socketserver
import ssl
import subprocess
import sys
import tempfile
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit

SOCKET, LOG = sys.argv[1], sys.argv[2]
UPSTREAM = urlsplit(os.environ.get("UPSTREAM", "https://api.anthropic.com"))
TOKEN = os.environ["DOOR_TOKEN"]
REPO = os.environ.get("TRIAL_REPO", "")
CHECKOUT = os.environ.get("TRIAL_CHECKOUT", "")
MODEL_PATHS = {"/v1/messages", "/v1/messages/count_tokens"}
DROP = {"host", "x-api-key", "authorization", "content-length", "accept-encoding", "connection"}


def note(text):
    """Add one line to the door's log."""
    with open(LOG, "a", encoding="utf-8") as log:
        log.write(text + "\n")


def shape(body):
    """The names in a request: fields, kinds of content and tools. No values."""
    data = json.loads(body)
    kinds = sorted(
        {
            block.get("type")
            for message in data.get("messages", [])
            if isinstance(message.get("content"), list)
            for block in message["content"]
        }
    )
    tools = sorted({tool.get("type") or "custom" for tool in data.get("tools", [])})
    return f"fields={sorted(data)} content={kinds} tool-types={tools} model={data.get('model')}"


class Door(BaseHTTPRequestHandler):
    """One request from the box."""

    def log_message(self, *args):
        """Say nothing of its own."""

    def answer(self, status, data=b""):
        """Send a short answer."""
        self.send_response(status)
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_CONNECT(self):
        """No tunnel to anywhere in this trial."""
        note(f"CONNECT {self.path} refused")
        self.answer(403)

    def do_GET(self):
        """Nothing is read from the model service."""
        note(f"GET {urlsplit(self.path).path} refused")
        self.answer(403)

    def do_HEAD(self):
        """Claude Code may ask whether the address is there."""
        note(f"HEAD {urlsplit(self.path).path} refused")
        self.answer(403)

    def do_POST(self):
        """A model call or a harness command."""
        body = self.rfile.read(int(self.headers.get("content-length", 0)))
        path = urlsplit(self.path).path
        if path.startswith("/harness/"):
            return self.command_outside(path.removeprefix("/harness/"), body)
        if path not in MODEL_PATHS:
            note(f"POST {path} refused")
            return self.answer(403)
        self.model(path, body)

    def command_outside(self, name, body):
        """The two commands of the trial, run outside the box."""
        if name == "repo-name":
            run = subprocess.run(
                ["gh", "api", f"repos/{REPO}", "--jq", ".full_name"], capture_output=True
            )
            note(f"harness repo-name exit={run.returncode}")
            return self.answer(200 if run.returncode == 0 else 500, run.stdout)
        if name == "push":
            with tempfile.TemporaryDirectory() as folder:
                bundle = Path(folder) / "in.bundle"
                bundle.write_bytes(body)
                bare = Path(folder) / "bare"
                subprocess.run(["git", "clone", "-q", "--bare", CHECKOUT, str(bare)], check=True)
                got = subprocess.run(
                    ["git", "-C", str(bare), "fetch", "-q", str(bundle), "HEAD"],
                    capture_output=True,
                )
                shown = subprocess.run(
                    ["git", "-C", str(bare), "show", "--stat", "--format=%s", "FETCH_HEAD"],
                    capture_output=True,
                    text=True,
                )
            ok = got.returncode == 0 and "trial.txt" in shown.stdout
            note(f"harness push bundle-bytes={len(body)} took={ok}")
            return self.answer(200 if ok else 500, b"taken\n" if ok else b"not taken\n")
        note(f"harness {name} refused")
        self.answer(403)

    def model(self, path, body):
        """Pass a model call on with the sign-in added, and stream the answer back."""
        headers = {k: v for k, v in self.headers.items() if k.lower() not in DROP}
        headers["authorization"] = f"Bearer {TOKEN}"
        beta = headers.get("anthropic-beta", "")
        note(f"POST {path} header-names={sorted(k.lower() for k in self.headers)}")
        note(f"  beta={beta}")
        note(f"  {shape(body)}")
        if "oauth-2025-04-20" not in beta:
            headers["anthropic-beta"] = ",".join(filter(None, [beta, "oauth-2025-04-20"]))
            note("  (the door added the oauth beta)")
        if UPSTREAM.scheme == "https":
            out = http.client.HTTPSConnection(
                UPSTREAM.netloc, timeout=300, context=ssl.create_default_context()
            )
        else:
            out = http.client.HTTPConnection(UPSTREAM.netloc, timeout=300)
        query = urlsplit(self.path).query
        out.request("POST", path + (f"?{query}" if query else ""), body, headers)
        reply = out.getresponse()
        note(f"  -> {reply.status}")
        if reply.status >= 400:
            data = reply.read()
            try:
                note(f"  error type={json.loads(data)['error']['type']}")
            except (ValueError, KeyError, TypeError):
                note("  error with no type")
            self.send_response(reply.status)
            self.send_header("content-type", reply.headers.get("content-type", ""))
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        self.send_response(reply.status)
        self.send_header("content-type", reply.headers.get("content-type", ""))
        self.send_header("connection", "close")
        self.end_headers()
        while chunk := reply.read1(65536):
            self.wfile.write(chunk)
            self.wfile.flush()
        self.close_connection = True


class Server(socketserver.ThreadingUnixStreamServer):
    """The door's socket."""

    daemon_threads = True

    def get_request(self):
        """A unix socket has no address, which the handler wants."""
        request, _ = super().get_request()
        return request, ("box", 0)


Server(SOCKET, Door).serve_forever()
