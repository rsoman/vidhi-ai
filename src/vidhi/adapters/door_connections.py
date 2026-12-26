"""The connections of the team container's proxy: keeping track of them and moving bytes."""

import http.client
import selectors
import socket
import ssl
import threading
import time
from contextlib import suppress
from urllib.parse import SplitResult

WAIT_TO_CONNECT = 30
# How long to go on taking in what a refused connection is still sending.
LINGER = 1.0
WAIT_FOR_CLAUDE = 600


class Connections:
    """The open connections, so that all of them can be ended when the step is over."""

    def __init__(self) -> None:
        """Start with none."""
        self._open: set[socket.socket] = set()
        self._lock = threading.Lock()
        self._ended = False

    def track(self, connection: socket.socket) -> None:
        """Remember a connection. It is ended at once when the step is already over."""
        with self._lock:
            self._open.add(connection)
            if self._ended:
                end(connection)

    def forget(self, connection: socket.socket) -> None:
        """Stop remembering a connection that is over."""
        with self._lock:
            self._open.discard(connection)

    def count(self) -> int:
        """How many connections are open."""
        with self._lock:
            return len(self._open)

    def end_all(self) -> None:
        """End every connection, also those made from now on."""
        with self._lock:
            self._ended = True
            for connection in self._open:
                end(connection)


def end(connection: socket.socket) -> None:
    """Stop all traffic on a connection, also one another thread is waiting on."""
    # The plain socket's way, because a secure socket's own way drops the encryption first,
    # and another thread could then send in clear text.
    with suppress(OSError):
        socket.socket.shutdown(connection, socket.SHUT_RDWR)


def connect_to(host: str, port: int) -> socket.socket:
    """Open a connection to a website."""
    return socket.create_connection((host, port), timeout=WAIT_TO_CONNECT)


def call_claude(
    address: SplitResult, trusted: str, connections: Connections
) -> http.client.HTTPConnection:
    """A connection to Claude, tracked before the secure greeting so that it can be ended."""
    secure = address.scheme == "https"
    host = address.hostname or ""
    port = address.port or (443 if secure else 80)
    plain = socket.create_connection((host, port), timeout=WAIT_TO_CONNECT)
    plain.settimeout(WAIT_FOR_CLAUDE)
    out = http.client.HTTPConnection(address.netloc)
    if not secure:
        connections.track(plain)
        out.sock = plain
        return out
    context = ssl.create_default_context(cafile=trusted or None)
    wrapped = context.wrap_socket(plain, server_hostname=host, do_handshake_on_connect=False)
    connections.track(wrapped)
    out.sock = wrapped
    try:
        wrapped.do_handshake()
    except OSError:
        connections.forget(wrapped)
        wrapped.close()
        raise
    return out


def copy_both_ways(box: socket.socket, site: socket.socket) -> None:
    """Pass bytes between the two connections until one of them ends."""
    with selectors.DefaultSelector() as waiting:
        waiting.register(box, selectors.EVENT_READ, site)
        waiting.register(site, selectors.EVENT_READ, box)
        while True:
            for key, _ in waiting.select():
                data = key.fileobj.recv(65536)  # type: ignore[union-attr]
                if not data:
                    return
                key.data.sendall(data)


def drop_rest(line: socket.socket, limit: int) -> None:
    """Take in what is still being sent on a refused connection, so that the sender reads the
    answer instead of finding the connection broken. It stops after a short time."""
    with suppress(OSError):
        line.shutdown(socket.SHUT_WR)
        line.settimeout(LINGER)
        end = time.monotonic() + LINGER
        while limit > 0 and time.monotonic() < end and (part := line.recv(65536)):
            limit -= len(part)
