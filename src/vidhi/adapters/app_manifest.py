"""Creates a GitHub App from a filled-in description (GitHub's "manifest flow").

A small web server on this computer only opens a page that sends the description to GitHub. When
the owner clicks Create, GitHub sends the browser back with a one-time code, which is traded for
the App's id, name and private key. Nothing else GitHub returns is kept.
"""

import html
import json
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, cast
from urllib.parse import parse_qs, urlsplit

import httpx

# Claude Code stops a command after 10 minutes at the most, so the wait ends before that.
WAIT_SECONDS = 8 * 60
_LEFT = "If the App now exists on GitHub, delete it there or make a new key for it."
_DONE_PAGE = "Done. You can close this page and go back to vidhi."


class NotCreated(Exception):
    """No App and key came back; the message says why and never holds a secret."""


@dataclass(frozen=True)
class CreatedApp:
    """The three things kept of a new App. The key is left out when it is printed."""

    id: int
    slug: str
    pem: str = field(repr=False)


def create_app(
    manifest: dict[str, Any],
    organization: str,
    *,
    open_page: Callable[[str], bool],
    wait_seconds: float = WAIT_SECONDS,
    transport: httpx.BaseTransport | None = None,
) -> CreatedApp:
    """Open GitHub with the App filled in, wait for the owner's click and fetch the new App."""
    code = _wait_for_code(manifest, organization, open_page, wait_seconds)
    return _exchange(code, transport)


class _Listener(ThreadingHTTPServer):
    """A server on this computer only, holding the check word and the code that came back."""

    daemon_threads = True

    def __init__(self, manifest: dict[str, Any], organization: str) -> None:
        """Pick a free port and a check word that only this run knows."""
        super().__init__(("127.0.0.1", 0), _Handler)
        self.organization = organization
        self.state = secrets.token_urlsafe(16)
        self.address = f"127.0.0.1:{self.server_address[1]}"
        self.manifest = {**manifest, "redirect_url": f"http://{self.address}/done"}
        # Where the form is, and whether it was already handed out.
        self.form_path = f"/{secrets.token_urlsafe(16)}"
        self.served = False
        self.code = ""
        self.answered = threading.Event()


class _Handler(BaseHTTPRequestHandler):
    """Serves the form, and takes GitHub's answer."""

    timeout = 10

    def do_GET(self) -> None:
        """The form once at its own address, GitHub's answer at "/done"; else refused."""
        url, listener = urlsplit(self.path), cast(_Listener, self.server)
        # A page elsewhere that points a name at this computer is not answered.
        if self.headers.get("Host") != listener.address:
            self._send(400, "Refused.")
        elif url.path == listener.form_path and not listener.served:
            listener.served = True
            self._send(200, _form(listener))
        elif url.path == "/done":
            self._take(listener, parse_qs(url.query))
        else:
            self._send(404, "Not found.")

    def log_message(self, format: str, *args: Any) -> None:
        """Log nothing: the address holds the one-time code."""

    def _take(self, listener: _Listener, query: dict[str, list[str]]) -> None:
        """Keep the code, if the check word is the one this run sent."""
        state, code = query.get("state", [""])[0], query.get("code", [""])[0]
        if not code or not secrets.compare_digest(state.encode(), listener.state.encode()):
            self._send(400, "Refused: this answer is not for this run.")
            return
        listener.code = code
        self._send(200, _DONE_PAGE)
        listener.answered.set()

    def _send(self, status: int, body: str) -> None:
        """One small page."""
        data = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def _form(listener: _Listener) -> str:
    """A page that sends the filled-in description to GitHub by itself."""
    account = f"/organizations/{listener.organization}" if listener.organization else ""
    action = f"https://github.com{account}/settings/apps/new?state={listener.state}"
    value = html.escape(json.dumps(listener.manifest), quote=True)
    return (
        f'<form action="{html.escape(action)}" method="post">'
        f'<input type="hidden" name="manifest" value="{value}">'
        "<button>Continue to GitHub</button></form>"
        "<script>document.forms[0].submit()</script>"
    )


def _wait_for_code(
    manifest: dict[str, Any],
    organization: str,
    open_page: Callable[[str], bool],
    wait_seconds: float,
) -> str:
    """Serve the form until GitHub's answer arrives or the time is up."""
    try:
        listener = _Listener(manifest, organization)
    except OSError as error:
        raise NotCreated(f"Could not listen on this computer: {error.strerror}.") from None
    thread = threading.Thread(target=listener.serve_forever, args=(0.1,), daemon=True)
    thread.start()
    try:
        if not open_page(f"http://{listener.address}{listener.form_path}"):
            raise NotCreated(
                "Could not open a browser. Run `vidhi init` in a terminal on a computer "
                "that has one."
            )
        _wait(listener.answered, wait_seconds)
        return listener.code
    finally:
        listener.shutdown()
        listener.server_close()


def _wait(answered: threading.Event, seconds: float) -> None:
    """Wait in short turns, so the owner can stop the run at any time."""
    end = time.monotonic() + seconds
    while not answered.wait(min(0.5, seconds)):
        if time.monotonic() >= end:
            raise NotCreated("GitHub did not answer in time.")


def _exchange(code: str, transport: httpx.BaseTransport | None) -> CreatedApp:
    """Trade the one-time code for the new App. The code works once, for one hour."""
    try:
        with httpx.Client(transport=transport, timeout=30.0) as client:
            response = client.post(
                f"https://api.github.com/app-manifests/{code}/conversions",
                headers={"Accept": "application/vnd.github+json"},
            )
        if response.status_code != 201:
            raise NotCreated(f"GitHub refused the code with HTTP {response.status_code}. {_LEFT}")
        data = response.json()
        return CreatedApp(int(data["id"]), str(data["slug"]), str(data["pem"]))
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
        raise NotCreated(
            f"GitHub's answer could not be read: {type(error).__name__}. {_LEFT}"
        ) from None
