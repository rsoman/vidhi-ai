"""The proxy outside the container: listed websites and the harness's commands, nothing else."""

import http.client
import json
import os
import shutil
import socket
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Generator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field, fields
from pathlib import Path

import pytest

from vidhi.adapters import door as doors
from vidhi.adapters import door_connections
from vidhi.adapters.door import Allowed, Door, Reach, open_door
from vidhi.core.box_commands import BoxAnswer, BoxCall

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="the container runs on Linux")

# A request for one of the harness's commands, as the container sends it.
CALL = json.dumps(
    {
        "program": "harness-ledger",
        "args": ["show", "7"],
        "input": "",
        "branch": "",
        "head": "",
        "bundle": "",
    }
).encode()
MODEL_CALL = json.dumps({"model": "m", "messages": [{"role": "user", "content": "hi"}]}).encode()


def answered(call: BoxCall) -> BoxAnswer:
    """Stand in for running a command of the harness."""
    return BoxAnswer(0, "done", "")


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
    connect: Callable[[str, int], socket.socket] | None = None,
) -> Generator[Door]:
    """A door with pypi.org on its list."""
    allowed = Allowed(("pypi.org",), answered)
    with open_door(folder / "door", allowed, Reach(connect or Sites())) as opened:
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
    path: str = "/harness",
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


def test_the_door_holds_no_sign_in_and_knows_no_model_service() -> None:
    """It is given only the websites and the commands."""
    assert [each.name for each in fields(Allowed)] == ["sites", "commands"]
    assert [each.name for each in fields(Reach)] == ["connect"]


@pytest.mark.parametrize(
    "path", ["/v1/messages", "/v1/messages?beta=true", "/v1/messages/count_tokens"]
)
def test_a_call_to_a_model_is_not_passed_on(folder: Path, path: str) -> None:
    """Claude Code runs outside, so nothing inside has a reason to ask."""
    sites = Sites()
    with door(folder, sites) as opened:
        status, _, _ = ask(folder, path=path, body=MODEL_CALL)
    assert status == 403
    assert sites.asked == []
    assert len(opened.refusals) == 1


def test_what_the_container_asked_for_is_recorded_plain_and_short(folder: Path) -> None:
    """The team chooses the path, and people read the record."""
    with door(folder) as opened:
        status, _, _ = ask(folder, path="/@owner`x`<!--" + "a" * 500, body=MODEL_CALL)
    assert status == 403
    [reason] = opened.refusals
    assert "owner" in reason and len(reason) < 200
    assert not set("@`<>!\n") & set(reason)


def test_the_claude_service_is_refused_like_any_unlisted_website(folder: Path) -> None:
    """The record names it, without advice that no setting could follow."""
    sites = Sites()
    with door(folder, sites) as opened:
        first, near = tunnel(folder, "api.anthropic.com:443")
        near.close()
    assert first.startswith(b"HTTP/1.1 403")
    assert sites.asked == []
    assert len(opened.refusals) == 1
    assert "api.anthropic.com" in opened.refusals[0]
    assert "add it to the allowed websites" not in opened.refusals[0]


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
    sites = Sites()
    with door(folder, sites) as opened:
        status, _, _ = ask(folder, method, path)
    assert status in (403, 501)
    assert sites.asked == []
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
    ran: list[BoxCall] = []
    allowed = Allowed((), lambda call: ran.append(call) or answered(call))
    with open_door(folder / "door", allowed):
        connection = Inside(folder / "door")
        connection.putrequest("POST", "/harness")
        for name, value in headers.items():
            connection.putheader(name, value)
        connection.endheaders()
        status = connection.getresponse().status
        connection.close()
    assert (status, ran) == (403, [])


def tunnel(folder: Path, target: str) -> tuple[bytes, socket.socket]:
    """Ask for a tunnel, giving the answer's first line and the open connection."""
    near = socket.socket(socket.AF_UNIX)
    near.settimeout(10)
    answer = b""
    try:
        near.connect(str(folder / "door"))
        near.sendall(f"CONNECT {target} HTTP/1.1\r\nHost: {target}\r\n\r\n".encode())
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


def test_a_website_is_reached_at_the_port_asked_for() -> None:
    """The connection goes where it is told."""
    with (
        socket.create_server(("127.0.0.1", 0)) as listening,
        doors.connect_to("127.0.0.1", listening.getsockname()[1]) as made,
    ):
        assert made.getpeername() == listening.getsockname()


def test_a_request_that_breaks_the_door_prints_nothing(
    folder: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    """A fault while handling a request shows no traceback, which could hold a secret."""

    def fault(host: str, port: int) -> socket.socket:
        """Break in the middle of a request, with words in the error."""
        raise RuntimeError("made-up words in an error")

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


def closes_quickly(folder: Path, send: bytes) -> None:
    """Close the door while a request is stuck in it, and expect it to end at once."""
    before = threading.active_count()
    near = socket.socket(socket.AF_UNIX)
    near.settimeout(10)
    with door(folder):
        near.connect(str(folder / "door"))
        near.sendall(send)
        time.sleep(0.2)
        started = time.monotonic()
    assert time.monotonic() - started < 3
    with near:
        assert near.recv(1024) == b""
    assert threading.active_count() == before


WHOLE = b"POST /harness HTTP/1.1\r\nContent-Length: %d\r\n\r\n%s" % (len(CALL), CALL)


def test_closing_does_not_wait_for_a_half_sent_request(folder: Path) -> None:
    """A request the container never finishes ends with the step."""
    closes_quickly(folder, WHOLE[:-5])


def test_requests_that_never_arrive_do_not_block_other_calls(folder: Path) -> None:
    """Commands that announce a body and do not send it leave the others working."""
    stuck: list[socket.socket] = []
    with door(folder):
        for _ in range(10):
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


def test_finished_calls_are_forgotten(folder: Path) -> None:
    """The door does not keep every past connection."""
    with door(folder) as opened:
        for _ in range(5):
            ask(folder)
        time.sleep(0.2)
        assert opened.lines.count() == 0
