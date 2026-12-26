"""The proxy outside the container: it signs calls to Claude and opens only listed websites."""

import http.client
import json
import shutil
import socket
import sys
import tempfile
import threading
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from vidhi.adapters.door import Allowed, Door, Reach, open_door
from vidhi.core.claude_sign_in import API_KEY, SUBSCRIPTION, Kind

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="the container runs on Linux")

MADE_UP = "sk-made-up-secret-value"
CALL = json.dumps({"model": "m", "messages": [{"role": "user", "content": "hi"}]}).encode()


@dataclass
class Service:
    """A stand-in for the Claude service, which keeps what it was sent."""

    status: int = 200
    reply: tuple[bytes, ...] = (b"data: one\n\n", b"data: two\n\n")
    extra: dict[str, str] = field(default_factory=dict[str, str])
    got: list[tuple[str, dict[str, str], bytes]] = field(
        default_factory=list[tuple[str, dict[str, str], bytes]]
    )
    hold: threading.Event = field(default_factory=threading.Event)
    address: str = ""


@contextmanager
def service(**settings: object) -> Generator[Service]:
    """Run the stand-in service while the test uses it."""
    stand_in = Service(**settings)  # type: ignore[arg-type]

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            """Say nothing."""

        def do_POST(self) -> None:
            """Keep the request, then answer in two parts, the second when let go."""
            body = self.rfile.read(int(self.headers["content-length"]))
            headers = {name.lower(): value for name, value in self.headers.items()}
            stand_in.got.append((self.path, headers, body))
            self.send_response(stand_in.status)
            self.send_header("content-type", "text/event-stream")
            for name, value in stand_in.extra.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(stand_in.reply[0])
            self.wfile.flush()
            stand_in.hold.wait(5)
            self.wfile.write(b"".join(stand_in.reply[1:]))

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    stand_in.address = f"http://127.0.0.1:{server.server_port}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield stand_in
    finally:
        stand_in.hold.set()
        server.shutdown()
        server.server_close()


@pytest.fixture
def folder() -> Generator[Path]:
    """A short folder, because a socket's path may not be long."""
    made = Path(tempfile.mkdtemp(prefix="door"))
    yield made
    shutil.rmtree(made, ignore_errors=True)


@dataclass
class Sites:
    """Stands in for connecting to a website: notes who was asked for, and echoes."""

    asked: list[tuple[str, int]] = field(default_factory=list[tuple[str, int]])
    down: bool = False

    def __call__(self, host: str, port: int) -> socket.socket:
        """A connection whose other end sends back what it gets, in capitals."""
        self.asked.append((host, port))
        if self.down:
            raise OSError("no route")
        near, far = socket.socketpair()

        def echo() -> None:
            with far:
                while data := far.recv(1024):
                    far.sendall(data.upper())

        threading.Thread(target=echo, daemon=True).start()
        return near


@contextmanager
def door(
    folder: Path,
    claude: str = "http://127.0.0.1:9",
    kind: Kind = SUBSCRIPTION,
    connect: Callable[[str, int], socket.socket] | None = None,
) -> Generator[Door]:
    """A door with pypi.org on its list."""
    reach = Reach(claude, connect or Sites())
    with open_door(folder / "door", Allowed(("pypi.org",), kind, MADE_UP), reach) as opened:
        yield opened


class Inside(http.client.HTTPConnection):
    """A connection to the door's socket, as from inside the container."""

    def __init__(self, path: Path) -> None:
        """Remember which socket to use."""
        super().__init__("door", timeout=10)
        self.path = path

    def connect(self) -> None:
        """Connect to the socket file."""
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(10)
        self.sock.connect(str(self.path))


def ask(
    folder: Path,
    method: str = "POST",
    path: str = "/v1/messages",
    body: bytes = CALL,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], bytes]:
    """One request from inside, and the whole answer."""
    connection = Inside(folder / "door")
    try:
        connection.request(method, path, body, headers or {})
        reply = connection.getresponse()
        found = {name.lower(): value for name, value in reply.getheaders()}
        return reply.status, found, reply.read()
    finally:
        connection.close()


def test_a_call_to_claude_gets_the_subscription_sign_in(folder: Path) -> None:
    """The real token is added outside, in place of whatever the container sent."""
    with service() as claude, door(folder, claude.address) as opened:
        claude.hold.set()
        sent = {"authorization": "Bearer pretend", "x-api-key": "pretend"}
        sent |= {"anthropic-beta": "one", "anthropic-version": "2023-06-01"}
        status, headers, body = ask(folder, path="/v1/messages?beta=true", headers=sent)
    assert (status, body) == (200, b"data: one\n\ndata: two\n\n")
    assert headers["content-type"] == "text/event-stream"
    path, got, sent_body = claude.got[0]
    assert (path, sent_body) == ("/v1/messages?beta=true", CALL)
    assert got["authorization"] == f"Bearer {MADE_UP}"
    assert "x-api-key" not in got
    assert got["anthropic-beta"] == "one,oauth-2025-04-20"
    assert got["anthropic-version"] == "2023-06-01"
    assert opened.refusals == []


def test_the_sign_in_header_is_not_added_twice(folder: Path) -> None:
    """A request that already names the subscription feature keeps it once."""
    with service() as claude, door(folder, claude.address):
        claude.hold.set()
        ask(folder, headers={"anthropic-beta": "oauth-2025-04-20"})
    assert claude.got[0][1]["anthropic-beta"] == "oauth-2025-04-20"


def test_a_call_to_claude_gets_the_api_key(folder: Path) -> None:
    """With an API key the key is sent the way the service expects it."""
    with service() as claude, door(folder, claude.address, API_KEY):
        claude.hold.set()
        ask(folder, headers={"authorization": "Bearer pretend"})
    got = claude.got[0][1]
    assert got["x-api-key"] == MADE_UP
    assert "authorization" not in got and "anthropic-beta" not in got


def test_only_the_headers_claude_code_needs_are_passed_on(folder: Path) -> None:
    """A cookie, a made-up header or a strange query does not reach the service."""
    with service() as claude, door(folder, claude.address):
        claude.hold.set()
        headers = {"cookie": "a=b", "x-send-this": "data", "x-stainless-os": "Linux"}
        ask(folder, path="/v1/messages?leak=data", headers=headers)
    path, got, _ = claude.got[0]
    assert path == "/v1/messages"
    assert "cookie" not in got and "x-send-this" not in got
    assert got["x-stainless-os"] == "Linux"


def test_an_answer_arrives_as_it_is_made(folder: Path) -> None:
    """The first part is passed on before the service has finished."""
    with service() as claude, door(folder, claude.address):
        connection = Inside(folder / "door")
        connection.request("POST", "/v1/messages", CALL)
        reply = connection.getresponse()
        assert reply.read1(1024) == b"data: one\n\n"
        assert not claude.hold.is_set()
        claude.hold.set()
        assert reply.read() == b"data: two\n\n"
        connection.close()


def test_a_refusal_of_the_service_is_passed_back(folder: Path) -> None:
    """A limit or an error reaches Claude Code with the headers it acts on."""
    limited = {"retry-after": "7", "set-cookie": "a=b"}
    with service(status=429, extra=limited) as claude, door(folder, claude.address):
        claude.hold.set()
        status, headers, _ = ask(folder)
    assert (status, headers["retry-after"]) == (429, "7")
    assert "set-cookie" not in headers


def test_a_service_that_cannot_be_reached_gives_an_error(folder: Path) -> None:
    """The container is told the call failed, and nothing about the sign-in."""
    with door(folder):
        status, _, body = ask(folder)
    assert status == 502
    assert MADE_UP.encode() not in body


def test_a_request_the_rules_refuse_is_not_passed_on(folder: Path) -> None:
    """The service never sees it, and the refusal is kept for the record."""
    bad = json.dumps({"messages": [], "mcp_servers": []}).encode()
    with service() as claude, door(folder, claude.address) as opened:
        status, _, body = ask(folder, body=bad)
    assert (status, claude.got) == (403, [])
    assert b"mcp_servers" in body
    assert opened.refusals == [body.decode()]


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/v1/models"),
        ("PUT", "/v1/messages"),
        ("DELETE", "/v1/files/a"),
        ("GET", "http://pypi.org/simple/"),
        ("POST", "http://example.com/v1/messages"),
        ("BREW", "/"),
    ],
)
def test_nothing_else_is_passed_on(folder: Path, method: str, path: str) -> None:
    """No other method, path or unsecured website request goes anywhere."""
    with service() as claude, door(folder, claude.address):
        status, _, _ = ask(folder, method, path)
    assert status in (403, 501)
    assert claude.got == []


@pytest.mark.parametrize(
    "headers",
    [
        {"content-length": "many"},
        {"content-length": "-1"},
        {"content-length": "999999999"},
        {"transfer-encoding": "chunked"},
    ],
)
def test_a_body_of_unknown_or_huge_size_is_refused(folder: Path, headers: dict[str, str]) -> None:
    """What cannot be read whole is not passed on."""
    with service() as claude, door(folder, claude.address):
        connection = Inside(folder / "door")
        connection.putrequest("POST", "/v1/messages")
        for name, value in headers.items():
            connection.putheader(name, value)
        connection.endheaders()
        status = connection.getresponse().status
        connection.close()
    assert (status, claude.got) == (403, [])


def tunnel(folder: Path, target: str) -> tuple[bytes, socket.socket]:
    """Ask for a tunnel, giving the answer's first line and the open connection."""
    near = socket.socket(socket.AF_UNIX)
    near.settimeout(10)
    near.connect(str(folder / "door"))
    near.sendall(f"CONNECT {target} HTTP/1.1\r\nHost: {target}\r\n\r\n".encode())
    answer = b""
    while b"\r\n\r\n" not in answer and (data := near.recv(1024)):
        answer += data
    return answer.split(b"\r\n")[0], near


def test_a_listed_website_is_tunnelled_both_ways(folder: Path) -> None:
    """After the door agrees, bytes pass in both directions untouched."""
    sites = Sites()
    with door(folder, connect=sites):
        first, near = tunnel(folder, "PyPI.org:443")
        with near:
            near.sendall(b"hello")
            assert near.recv(1024) == b"HELLO"
            near.sendall(b"again")
            assert near.recv(1024) == b"AGAIN"
    assert first == b"HTTP/1.1 200 Connection established"
    assert sites.asked == [("pypi.org", 443)]


def test_another_website_is_refused_and_recorded(folder: Path) -> None:
    """Nothing is connected to, and the record names the website."""
    sites = Sites()
    with door(folder, connect=sites) as opened:
        first, near = tunnel(folder, "example.com:443")
        near.close()
    assert first.startswith(b"HTTP/1.1 403")
    assert sites.asked == []
    assert opened.refusals[0].startswith("Refused website: example.com.")


def test_a_listed_website_that_is_down_gives_an_error(folder: Path) -> None:
    """The container is told the website could not be reached."""
    with door(folder, connect=Sites(down=True)):
        first, near = tunnel(folder, "pypi.org:443")
        near.close()
    assert first.startswith(b"HTTP/1.1 502")


def test_closing_the_door_ends_every_tunnel_and_removes_the_socket(folder: Path) -> None:
    """Nothing can pass once the step is over."""
    with door(folder, connect=Sites()):
        _, near = tunnel(folder, "pypi.org:443")
    with near:
        assert near.recv(1024) == b""
    assert not (folder / "door").exists()


def test_the_sign_in_is_never_printed(folder: Path, capfd: pytest.CaptureFixture[str]) -> None:
    """Neither a good call, a refused one nor a broken one prints the token."""
    with service() as claude, door(folder, claude.address) as opened:
        claude.hold.set()
        ask(folder)
        ask(folder, "GET")
    with door(folder) as broken:
        ask(folder)
    printed = capfd.readouterr()
    assert MADE_UP not in printed.out + printed.err
    assert MADE_UP not in "".join(opened.refusals + broken.refusals)


def test_the_sign_in_does_not_show_when_the_settings_are_printed() -> None:
    """Printing what a step may reach, in an error or a log, does not show the token."""
    assert MADE_UP not in repr(Allowed(("pypi.org",), SUBSCRIPTION, MADE_UP))
