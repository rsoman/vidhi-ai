"""The proxy outside the team's container, its only way out. It listens on a socket file.

It signs calls to Claude, so the container never holds the sign-in, and it opens a path to the
listed websites. Everything else is refused.
"""

import http.client
import select
import socket
import socketserver
import ssl
import threading
from collections.abc import Callable, Generator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from vidhi.core.claude_sign_in import SUBSCRIPTION, Kind
from vidhi.core.door_rules import model_refusal, site_refusal

CLAUDE = "https://api.anthropic.com"
SUBSCRIPTION_FEATURE = "oauth-2025-04-20"
BODY_LIMIT = 32 * 1024 * 1024
WAIT_FOR_CLAUDE = 600
WAIT_FOR_SITE = 30
# The only headers passed on, from the container to Claude and back.
FROM_BOX = ("anthropic-", "content-type", "user-agent", "x-app", "x-claude-code-", "x-stainless-")
TO_BOX = ("anthropic-", "content-type", "request-id", "retry-after", "x-should-retry")

Connect = Callable[[str, int], socket.socket]


def connect_to(host: str, port: int) -> socket.socket:
    """Open a connection to a website."""
    return socket.create_connection((host, port), timeout=WAIT_FOR_SITE)


@dataclass(frozen=True)
class Allowed:
    """What a step may reach: the listed websites, and Claude with this sign-in."""

    sites: tuple[str, ...]
    kind: Kind
    secret: str = field(repr=False)


@dataclass(frozen=True)
class Reach:
    """How the proxy gets to Claude and to websites."""

    claude: str = CLAUDE
    connect: Connect = connect_to


class Door(socketserver.ThreadingMixIn, socketserver.TCPServer):
    """The listening proxy, with what it allows and what it has refused."""

    address_family = getattr(socket, "AF_UNIX", socket.AF_INET)
    daemon_threads = False
    block_on_close = True

    def __init__(self, path: Path, allowed: Allowed, reach: Reach) -> None:
        """Start listening on the socket file."""
        self.sites = allowed.sites
        self.kind = allowed.kind
        self.secret = allowed.secret.strip()
        self.upstream = urlsplit(reach.claude)
        self.connect = reach.connect
        self.refusals: list[str] = []
        self._open: set[socket.socket] = set()
        self._lock = threading.Lock()
        self._closed = False
        super().__init__(str(path), Request)  # type: ignore[arg-type]

    def get_request(self) -> tuple[socket.socket, Any]:
        """Take a connection from the container and remember it."""
        connection, _ = super().get_request()
        self.track(connection)
        return connection, ("box", 0)

    def track(self, connection: socket.socket) -> None:
        """Remember a connection, so that closing the door ends it."""
        with self._lock:
            self._open.add(connection)
            if self._closed:
                end(connection)

    def forget(self, connection: socket.socket) -> None:
        """Stop remembering a connection that is over."""
        with self._lock:
            self._open.discard(connection)

    def shutdown_request(self, request: Any) -> None:
        """Forget a container connection as it is closed."""
        self.forget(request)
        super().shutdown_request(request)

    def handle_error(self, request: Any, client_address: Any) -> None:
        """Print nothing when a request breaks, so that no header can reach a log."""

    def close(self) -> None:
        """End every connection and stop listening."""
        self.shutdown()
        with self._lock:
            self._closed = True
            for connection in self._open:
                end(connection)
        self.server_close()

    def sign(self, headers: dict[str, str]) -> None:
        """Add the real sign-in to the headers of a call to Claude."""
        if self.kind != SUBSCRIPTION:
            headers["x-api-key"] = self.secret
            return
        headers["authorization"] = f"Bearer {self.secret}"
        features = [name for name in headers.get("anthropic-beta", "").split(",") if name]
        if SUBSCRIPTION_FEATURE not in features:
            headers["anthropic-beta"] = ",".join([*features, SUBSCRIPTION_FEATURE])


def end(connection: socket.socket) -> None:
    """Stop all traffic on a connection, also one another thread is waiting on."""
    with suppress(OSError):
        connection.shutdown(socket.SHUT_RDWR)


class Request(BaseHTTPRequestHandler):
    """One request from the container."""

    server: Door  # pyright: ignore[reportIncompatibleVariableOverride]
    protocol_version = "HTTP/1.1"
    timeout = WAIT_FOR_CLAUDE

    def log_message(self, format: str, *args: Any) -> None:
        """Print nothing."""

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

    def forbid(self, reason: str) -> None:
        """Keep the reason for the step's record, then refuse."""
        self.server.refusals.append(reason)
        self.refuse(403, reason)

    def do_GET(self) -> None:
        """Nothing is fetched for the container."""
        self.forbid(f"Refused: {self.command} {self.path.partition('?')[0]}.")

    do_HEAD = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_GET

    def do_POST(self) -> None:
        """Pass a call to Claude on, when the rules allow it."""
        size = self.headers.get("content-length", "")
        if "transfer-encoding" in self.headers or not size.isdigit() or int(size) > BODY_LIMIT:
            return self.forbid("Refused a request whose size is unknown or too large.")
        body = self.rfile.read(int(size))
        reason = model_refusal("POST", self.path, body)
        if reason:
            return self.forbid(reason)
        self.ask_claude(body)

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
        if door.upstream.scheme == "https":
            out: http.client.HTTPConnection = http.client.HTTPSConnection(
                door.upstream.netloc,
                timeout=WAIT_FOR_CLAUDE,
                context=ssl.create_default_context(),
            )
        else:
            out = http.client.HTTPConnection(door.upstream.netloc, timeout=WAIT_FOR_CLAUDE)
        try:
            self.relay(out, path, body, headers)
        finally:
            if out.sock:
                door.forget(out.sock)
            out.close()

    def relay(
        self, out: http.client.HTTPConnection, path: str, body: bytes, headers: dict[str, str]
    ) -> None:
        """Make the call and copy the answer to the container."""
        try:
            out.connect()
            self.server.track(out.sock)
            out.request("POST", path, body, headers)
            reply = out.getresponse()
        except (OSError, http.client.HTTPException, ValueError):
            return self.refuse(502, "Claude could not be reached.")
        self.close_connection = True
        self.send_response(reply.status)
        for name, value in reply.getheaders():
            if name.lower().startswith(TO_BOX):
                self.send_header(name, value)
        self.send_header("connection", "close")
        self.end_headers()
        while part := reply.read1(65536):
            self.wfile.write(part)

    def do_CONNECT(self) -> None:
        """Open a path to a listed website and copy bytes both ways."""
        reason = site_refusal(self.path, self.server.sites)
        if reason:
            return self.forbid(reason)
        host, _, port = self.path.lower().rpartition(":")
        try:
            site = self.server.connect(host.removesuffix("."), int(port))
        except OSError:
            return self.refuse(502, f"Could not reach {host}.")
        self.server.track(site)
        with site:
            try:
                self.wfile.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
                copy_both_ways(self.connection, site)
            finally:
                self.server.forget(site)
                self.close_connection = True


def copy_both_ways(box: socket.socket, site: socket.socket) -> None:
    """Pass bytes between the two connections until one of them ends."""
    other = {box: site, site: box}
    while True:
        ready, _, _ = select.select(list(other), [], [])
        for source in ready:
            data = source.recv(65536)
            if not data:
                return
            other[source].sendall(data)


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
        path.unlink(missing_ok=True)
