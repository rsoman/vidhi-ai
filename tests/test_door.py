"""The proxy outside the container: it signs calls to Claude and opens only listed websites."""

import http.client
import json
import os
import shutil
import socket
import ssl
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Generator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import ip_address
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from vidhi.adapters import door as doors
from vidhi.adapters import door_connections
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
    # A file with a certificate and its key, to answer over https.
    certificate: str = ""
    # Whether the answer breaks off before its end.
    broken: bool = False


class Quiet(ThreadingHTTPServer):
    """A stand-in server that says nothing when a connection breaks."""

    def handle_error(self, request: object, client_address: object) -> None:
        """Say nothing."""


@contextmanager
def service(**settings: object) -> Generator[Service]:
    """Run the stand-in service while the test uses it."""
    stand_in = Service(**settings)  # type: ignore[arg-type]

    class Handler(BaseHTTPRequestHandler):
        """Answers each call the way the test asked for."""

        def log_message(self, format: str, *args: object) -> None:
            """Say nothing."""

        def do_POST(self) -> None:
            """Keep the request, then answer in two parts, the second when let go."""
            body = self.rfile.read(int(self.headers["content-length"]))
            headers = {name.lower(): value for name, value in self.headers.items()}
            stand_in.got.append((self.path, headers, body))
            self.send_response(stand_in.status)
            self.send_header("content-type", "text/event-stream")
            if stand_in.broken:
                self.send_header("transfer-encoding", "chunked")
                self.protocol_version = "HTTP/1.1"
            for name, value in stand_in.extra.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(stand_in.reply[0])
            self.wfile.flush()
            stand_in.hold.wait(5)
            if not stand_in.broken:
                self.wfile.write(b"".join(stand_in.reply[1:]))

    server = Quiet(("127.0.0.1", 0), Handler)
    scheme = "http"
    if stand_in.certificate:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(stand_in.certificate)
        server.socket = context.wrap_socket(server.socket, server_side=True)
        scheme = "https"
    stand_in.address = f"{scheme}://127.0.0.1:{server.server_port}"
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
            """Send back what arrives, until the other end closes."""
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
    trusted: str = "",
) -> Generator[Door]:
    """A door with pypi.org on its list."""
    reach = Reach(claude, connect or Sites(), trusted)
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
        ask(folder, path="/v1/messages?beta=true&leak=data", headers=headers)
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
    with service() as claude, door(folder, claude.address) as opened:
        status, _, _ = ask(folder, method, path)
    assert status in (403, 501)
    assert claude.got == []
    assert len(opened.refusals) == 1


@pytest.mark.parametrize(
    ("method", "path", "status"),
    [("DELETE", "/v1/files/a", 403), ("BREW", "/", 501), ("POST", "http://example.com/a", 403)],
)
def test_a_refusal_reaches_a_container_that_is_still_sending(
    folder: Path, method: str, path: str, status: int
) -> None:
    """The text sent after the headers is taken in, so the answer is read and not lost."""
    with door(folder):
        connection = Inside(folder / "door")
        try:
            connection.putrequest(method, path)
            connection.putheader("content-length", str(len(CALL)))
            connection.endheaders()
            time.sleep(0.2)
            connection.send(CALL)
            assert connection.getresponse().status == status
        finally:
            connection.close()


@pytest.mark.parametrize(
    "headers",
    [
        {"content-length": "many"},
        {"content-length": "-1"},
        {"content-length": "999999999"},
        {"transfer-encoding": "chunked"},
        {"transfer-encoding": "chunked", "content-length": "5"},
        {"content-length": "\u00b2"},
        {"content-length": "9" * 5000},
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
    try:
        while b"\r\n\r\n" not in answer and (data := near.recv(1024)):
            answer += data
    except OSError:
        near.close()
        raise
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


@pytest.fixture
def certificate(folder: Path) -> str:
    """A certificate for this computer that nobody trusts unless told to."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "stand-in")])
    now = datetime.now(UTC)
    made = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(1)
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(
            x509.SubjectAlternativeName([x509.IPAddress(ip_address("127.0.0.1"))]), False
        )
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), True)
        .sign(key, hashes.SHA256())
    )
    path = folder / "certificate.pem"
    path.write_bytes(
        made.public_bytes(serialization.Encoding.PEM)
        + key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    return str(path)


def test_claude_is_reached_over_a_checked_secure_connection() -> None:
    """Left alone, the token goes only to Anthropic, over https."""
    assert Reach().claude == "https://api.anthropic.com"
    assert Reach().trusted == ""


def test_a_trusted_secure_service_is_called(folder: Path, certificate: str) -> None:
    """The call goes over https and arrives with the sign-in."""
    with service(certificate=certificate) as claude:
        claude.hold.set()
        with door(folder, claude.address, trusted=certificate):
            status, _, body = ask(folder)
    assert (status, body) == (200, b"data: one\n\ndata: two\n\n")
    assert claude.got[0][1]["authorization"] == f"Bearer {MADE_UP}"


def test_an_untrusted_service_gets_nothing(folder: Path, certificate: str) -> None:
    """A certificate that cannot be checked stops the call before the token is sent."""
    with service(certificate=certificate) as claude, door(folder, claude.address):
        status, _, _ = ask(folder)
    assert (status, claude.got) == (502, [])


def test_a_website_is_reached_at_the_port_asked_for() -> None:
    """The connection goes where it is told."""
    with (
        socket.create_server(("127.0.0.1", 0)) as listening,
        doors.connect_to("127.0.0.1", listening.getsockname()[1]) as made,
    ):
        assert made.getpeername() == listening.getsockname()


def test_a_sign_in_with_a_newline_still_works(folder: Path) -> None:
    """A secret saved with a line ending is sent without it."""
    with service() as claude:
        claude.hold.set()
        allowed = Allowed((), SUBSCRIPTION, f"{MADE_UP}\n")
        with open_door(folder / "door", allowed, Reach(claude.address, Sites())):
            assert ask(folder)[0] == 200
    assert claude.got[0][1]["authorization"] == f"Bearer {MADE_UP}"


def test_a_request_that_breaks_the_door_prints_nothing(
    folder: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    """A fault while handling a request shows no traceback, which could hold the sign-in."""

    def fault(host: str, port: int) -> socket.socket:
        """Break in the middle of a request, with the token in the error."""
        raise RuntimeError(MADE_UP)

    with door(folder, connect=fault):
        _, near = tunnel(folder, "pypi.org:443")
        with near:
            assert near.recv(1024) == b""
    printed = capfd.readouterr()
    assert printed.out + printed.err == ""


def test_the_record_holds_each_refusal_once_and_not_without_end(folder: Path) -> None:
    """A script that keeps trying does not fill the step's record."""
    with door(folder) as opened:
        for number in (1, 1, *range(2, 70)):
            tunnel(folder, f"site{number}.test:443")[1].close()
    assert len(set(opened.refusals)) == len(opened.refusals) == 51
    assert opened.refusals[-1] == "More requests were refused than are listed here."


def test_an_answer_that_breaks_off_does_not_look_complete(folder: Path) -> None:
    """The container can tell that part of the answer is missing."""
    with service(broken=True) as claude:
        claude.hold.set()
        with door(folder, claude.address):
            connection = Inside(folder / "door")
            connection.request("POST", "/v1/messages", CALL)
            with pytest.raises(http.client.IncompleteRead):
                connection.getresponse().read()
            connection.close()


def test_many_connections_at_once_are_all_served(folder: Path) -> None:
    """An installer that opens many downloads at once is not turned away."""
    opened_now: list[socket.socket] = []
    with door(folder, connect=Sites()):
        for _ in range(60):
            first, near = tunnel(folder, "pypi.org:443")
            assert first.startswith(b"HTTP/1.1 200")
            opened_now.append(near)
    for near in opened_now:
        near.close()


def test_too_many_connections_are_turned_away(folder: Path) -> None:
    """The container cannot use up the machine's connections."""
    opened_now: list[socket.socket] = []
    with door(folder, connect=Sites()):
        for _ in range(doors.AT_ONCE):
            opened_now.append(tunnel(folder, "pypi.org:443")[1])
        try:
            first, near = tunnel(folder, "pypi.org:443")
        except ConnectionError:
            first = b""
        else:
            near.close()
        assert first == b""
        for one in opened_now:
            one.close()


def test_a_tunnel_works_when_the_machine_has_many_files_open(folder: Path) -> None:
    """A high connection number does not break a tunnel."""
    with open("/dev/null", "rb") as nothing:
        spare = [os.dup(nothing.fileno()) for _ in range(1100)]
    try:
        with door(folder, connect=Sites()):
            _, near = tunnel(folder, "pypi.org:443")
            with near:
                near.sendall(b"hi")
                assert near.recv(1024) == b"HI"
    finally:
        for number in spare:
            os.close(number)


@contextmanager
def silent_service() -> Generator[str]:
    """A service that takes a connection and then never says anything."""
    with socket.create_server(("127.0.0.1", 0)) as listening:
        yield f"127.0.0.1:{listening.getsockname()[1]}"


def closes_quickly(folder: Path, claude: str, send: bytes) -> None:
    """Close the door while a request is stuck in it, and expect it to end at once."""
    before = threading.active_count()
    near = socket.socket(socket.AF_UNIX)
    near.settimeout(10)
    with door(folder, claude):
        near.connect(str(folder / "door"))
        near.sendall(send)
        time.sleep(0.2)
        started = time.monotonic()
    assert time.monotonic() - started < 3
    with near:
        assert near.recv(1024) == b""
    assert threading.active_count() == before


WHOLE = b"POST /v1/messages HTTP/1.1\r\nContent-Length: %d\r\n\r\n%s" % (len(CALL), CALL)


@pytest.mark.parametrize("scheme", ["http", "https"])
def test_closing_does_not_wait_for_a_service_that_says_nothing(folder: Path, scheme: str) -> None:
    """A call that is waiting for Claude, or for the secure greeting, ends with the step."""
    with silent_service() as address:
        closes_quickly(folder, f"{scheme}://{address}", WHOLE)


def test_closing_does_not_wait_for_a_half_sent_request(folder: Path) -> None:
    """A request the container never finishes ends with the step."""
    closes_quickly(folder, "http://127.0.0.1:9", WHOLE[:-5])


def test_requests_that_never_arrive_do_not_block_other_calls(folder: Path) -> None:
    """Calls that announce a body and do not send it leave Claude reachable."""
    stuck: list[socket.socket] = []
    with service() as claude:
        claude.hold.set()
        with door(folder, claude.address):
            for _ in range(doors.CHECKED_AT_ONCE + 1):
                near = socket.socket(socket.AF_UNIX)
                near.connect(str(folder / "door"))
                near.sendall(WHOLE[:-5])
                stuck.append(near)
            assert ask(folder)[0] == 200
    for near in stuck:
        near.close()


def test_a_request_cut_short_is_not_recorded(folder: Path) -> None:
    """A half-sent request is no refusal worth telling the owner about."""
    near = socket.socket(socket.AF_UNIX)
    with door(folder) as opened:
        near.connect(str(folder / "door"))
        near.sendall(WHOLE[:-5])
        time.sleep(0.2)
    near.close()
    assert opened.refusals == []


def test_closing_does_not_wait_for_a_website_that_reads_nothing(folder: Path) -> None:
    """A tunnel stuck sending to a website ends with the step."""
    far_ends: list[socket.socket] = []

    def deaf(host: str, port: int) -> socket.socket:
        """A website that accepts the connection and never reads."""
        near, far = socket.socketpair()
        far_ends.append(far)
        return near

    with door(folder, connect=deaf):
        _, box = tunnel(folder, "pypi.org:443")
        box.settimeout(0.5)
        # Send until the proxy itself is stuck and takes no more.
        with suppress(TimeoutError):
            while True:
                box.send(b"x" * 65536)
        started = time.monotonic()
    assert time.monotonic() - started < 3
    box.close()
    far_ends[0].close()


def test_ending_a_connection_leaves_its_encryption_in_place() -> None:
    """A secure socket's own way of closing would let a late send go out in clear text."""

    class Watched(socket.socket):
        """A socket that notes when its own closing is used."""

        used = False

        def shutdown(self, how: int) -> None:
            """Note the use."""
            self.used = True

    first, second = socket.socketpair()
    with Watched(fileno=first.detach()) as watched, second:
        door_connections.end(watched)
        assert not watched.used
        assert second.recv(1) == b""


def test_the_claude_service_asked_for_as_a_website_is_not_recorded(folder: Path) -> None:
    """Claude Code tries this by itself, so it is refused without advice to the owner."""
    with door(folder) as opened:
        first, near = tunnel(folder, "api.anthropic.com:443")
        near.close()
    assert first.startswith(b"HTTP/1.1 403")
    assert opened.refusals == []


def test_finished_calls_are_forgotten(folder: Path) -> None:
    """The door does not keep every past connection."""
    with service() as claude:
        claude.hold.set()
        with door(folder, claude.address) as opened:
            for _ in range(5):
                ask(folder)
            time.sleep(0.2)
            assert opened.lines.count() == 0
