"""The proxy outside the team's container, its only way out. It listens on a socket file.

It signs calls to Claude, so the container never holds the sign-in, and it opens a path to the
listed websites. Everything else is refused.
"""

import http.client
import re
import socket
import socketserver
import threading
from collections.abc import Callable, Generator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from vidhi.adapters.door_commands import Commands
from vidhi.adapters.door_connections import (
    WAIT_FOR_CLAUDE,
    Connections,
    call_claude,
    connect_to,
    copy_both_ways,
    drop_rest,
)
from vidhi.core.box_commands import BoxAnswer, BoxCall
from vidhi.core.claude_sign_in import SUBSCRIPTION, Kind
from vidhi.core.door_rules import is_claude, model_refusal, plain_refusal, site_refusal

CLAUDE = "https://api.anthropic.com"
SUBSCRIPTION_FEATURE = "oauth-2025-04-20"
BODY_LIMIT = 32 * 1024 * 1024
# Limits that stop the container from using up the machine.
AT_ONCE = 100
CHECKED_AT_ONCE = 4
REFUSALS_KEPT = 50
LIST_FULL = "More requests were refused than are listed here."
# The only headers passed on, from the container to Claude and back.
FROM_BOX = ("anthropic-", "content-type", "user-agent", "x-app", "x-claude-code-", "x-stainless-")
TO_BOX = ("anthropic-", "content-type", "request-id", "retry-after", "x-should-retry")


@dataclass(frozen=True)
class Allowed:
    """What a step may reach: the listed websites, Claude with this sign-in, and the harness's
    own commands."""

    sites: tuple[str, ...]
    kind: Kind
    secret: str = field(repr=False)
    commands: Callable[[BoxCall], BoxAnswer] | None = None


@dataclass(frozen=True)
class Reach:
    """How the proxy gets to Claude and to websites. Only tests change these."""

    claude: str = CLAUDE
    connect: Callable[[str, int], socket.socket] = connect_to
    # A file with a certificate to trust instead of the machine's usual ones.
    trusted: str = ""


class Door(socketserver.ThreadingMixIn, socketserver.TCPServer):
    """The listening proxy, with what it allows and what it has refused."""

    address_family = getattr(socket, "AF_UNIX", socket.AF_INET)
    daemon_threads = False
    block_on_close = True
    request_queue_size = 128

    def __init__(self, path: Path, allowed: Allowed, reach: Reach) -> None:
        """Start listening on the socket file."""
        self.allowed = allowed
        self.reach = reach
        self.refusals: list[str] = []
        self.lines = Connections()
        self.checking = threading.Semaphore(CHECKED_AT_ONCE)
        self.commands = Commands(allowed.commands, self.checking)
        self._boxes: set[Any] = set()
        self._lock = threading.Lock()
        super().__init__(str(path), Request)  # type: ignore[arg-type]

    def get_request(self) -> tuple[socket.socket, Any]:
        """Take a connection from the container."""
        connection, _ = super().get_request()
        return connection, ("box", 0)

    def verify_request(self, request: Any, client_address: Any) -> bool:
        """Serve the connection, unless too many are open already."""
        with self._lock:
            if len(self._boxes) >= AT_ONCE:
                return False
            self._boxes.add(request)
        self.lines.track(request)
        return True

    def busy(self) -> bool:
        """Whether every place for a connection is taken."""
        return len(self._boxes) >= AT_ONCE

    def shutdown_request(self, request: Any) -> None:
        """Forget a container connection as it is closed."""
        with self._lock:
            self._boxes.discard(request)
        self.lines.forget(request)
        super().shutdown_request(request)

    def handle_error(self, request: Any, client_address: Any) -> None:
        """Print nothing when a request breaks, so that no header can reach a log."""

    def record(self, reason: str) -> None:
        """Keep a refusal for the step's record, once, and not without end."""
        with self._lock:
            if reason in self.refusals or LIST_FULL in self.refusals:
                return
            self.refusals.append(reason if len(self.refusals) < REFUSALS_KEPT else LIST_FULL)

    def close(self) -> None:
        """End every connection and stop listening."""
        self.commands.close()
        self.shutdown()
        self.lines.end_all()
        self.server_close()

    def sign(self, headers: dict[str, str]) -> None:
        """Add the real sign-in to the headers of a call to Claude."""
        secret = self.allowed.secret.strip()
        if self.allowed.kind != SUBSCRIPTION:
            headers["x-api-key"] = secret
            return
        headers["authorization"] = f"Bearer {secret}"
        features = [name for name in headers.get("anthropic-beta", "").split(",") if name]
        if SUBSCRIPTION_FEATURE not in features:
            headers["anthropic-beta"] = ",".join([*features, SUBSCRIPTION_FEATURE])


class Request(BaseHTTPRequestHandler):
    """One request from the container."""

    server: Door  # pyright: ignore[reportIncompatibleVariableOverride]
    protocol_version = "HTTP/1.1"
    timeout = WAIT_FOR_CLAUDE

    def log_message(self, format: str, *args: Any) -> None:
        """Print nothing."""

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        """Record a request of an unknown or broken kind before turning it down."""
        self.server.record("Refused a request the proxy does not know.")
        super().send_error(code, message, explain)
        drop_rest(self.connection, BODY_LIMIT)

    def refuse(self, status: int, reason: str) -> None:
        """Answer with the reason and end the connection."""
        data = reason.encode()
        self.close_connection = True
        self.send_response(status)
        self.send_header("content-type", "text/plain; charset=utf-8")
        self.send_header("content-length", str(len(data)))
        self.send_header("connection", "close")
        self.end_headers()
        self.wfile.write(data)
        drop_rest(self.connection, BODY_LIMIT)

    def forbid(self, reason: str) -> None:
        """Keep the reason for the step's record, then refuse."""
        self.server.record(reason)
        self.refuse(403, reason)

    def do_GET(self) -> None:
        """Nothing is fetched for the container. It may only ask whether the proxy is there."""
        if self.command == "GET" and self.path == "/alive":
            self.close_connection = True
            self.send_response(200)
            self.send_header("content-length", "0")
            return self.end_headers()
        self.forbid(plain_refusal(self.path, self.server.allowed.sites))

    do_HEAD = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_GET

    def do_POST(self) -> None:
        """Pass a call to Claude on, when the rules allow it."""
        if self.path.lower().startswith("http://"):
            return self.do_GET()
        size = self.headers.get("content-length", "")
        known = re.fullmatch(r"[0-9]{1,9}", size) and "transfer-encoding" not in self.headers
        if not known or int(size) > BODY_LIMIT:
            return self.forbid("Refused a request whose size is unknown or too large.")
        body = self.rfile.read(int(size))
        if len(body) < int(size):
            self.close_connection = True
            return
        if self.path == "/harness":
            return self.run_command(body)
        # Checking a large request takes much memory, so only a few are checked at a time.
        with self.server.checking:
            reason = model_refusal("POST", self.path, body)
        if reason:
            return self.forbid(reason)
        self.ask_claude(body)

    def run_command(self, body: bytes) -> None:
        """Run one of the harness's commands for the container and send back what it said."""
        data, reason = self.server.commands.answer(body)
        if reason:
            return self.forbid(reason)
        self.close_connection = True
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.send_header("connection", "close")
        self.end_headers()
        self.wfile.write(data)

    def ask_claude(self, body: bytes) -> None:
        """Send the call with the sign-in, and pass the answer back as it arrives."""
        door = self.server
        headers = {
            name.lower(): value
            for name, value in self.headers.items()
            if name.lower().startswith(FROM_BOX)
        }
        door.sign(headers)
        path, _, query = self.path.partition("?")
        path += "?beta=true" if query == "beta=true" else ""
        connection = None
        try:
            out = call_claude(urlsplit(door.reach.claude), door.reach.trusted, door.lines)
            connection = out.sock
            out.request("POST", path, body, headers)
            reply = out.getresponse()
        except (OSError, http.client.HTTPException, ValueError):
            return self.refuse(502, "Claude could not be reached.")
        else:
            self.pass_back(reply)
        finally:
            if connection:
                door.lines.forget(connection)
                connection.close()

    def pass_back(self, reply: http.client.HTTPResponse) -> None:
        """Copy the answer to the container, so that a broken one does not look complete."""
        self.close_connection = True
        self.send_response(reply.status)
        for name, value in reply.getheaders():
            if name.lower().startswith(TO_BOX):
                self.send_header(name, value)
        size = reply.getheader("content-length")
        if size:
            self.send_header("content-length", size)
        else:
            self.send_header("transfer-encoding", "chunked")
        self.send_header("connection", "close")
        self.end_headers()
        while part := reply.read1(65536):
            self.wfile.write(part if size else b"%x\r\n%s\r\n" % (len(part), part))
        if not size:
            self.wfile.write(b"0\r\n\r\n")

    def do_CONNECT(self) -> None:
        """Open a path to a listed website and copy bytes both ways."""
        reason = site_refusal(self.path, self.server.allowed.sites)
        if reason and is_claude(self.path):
            # Claude Code tries this by itself, and no setting would change the answer.
            return self.refuse(403, reason)
        if reason:
            return self.forbid(reason)
        host, _, port = self.path.lower().rpartition(":")
        try:
            site = self.server.reach.connect(host.removesuffix("."), int(port))
        except OSError:
            return self.refuse(502, f"Could not reach {host}.")
        self.server.lines.track(site)
        with site:
            try:
                self.close_connection = True
                self.wfile.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
                copy_both_ways(self.connection, site)
            finally:
                self.server.lines.forget(site)


@contextmanager
def open_door(path: Path, allowed: Allowed, reach: Reach | None = None) -> Generator[Door]:
    """Run the proxy while a step runs, and end every connection through it afterwards."""
    door = Door(path, allowed, reach or Reach())
    thread = threading.Thread(target=door.serve_forever, kwargs={"poll_interval": 0.05})
    thread.start()
    try:
        yield door
    finally:
        door.close()
        thread.join()
        # The container can put something else where the socket was; the folder goes anyway.
        with suppress(OSError):
            path.unlink(missing_ok=True)
