"""Receives Claude Code's usage reports on this computer, for the one run that has no other way to
say what it used: the interview in the terminal. Nothing leaves the computer.
"""

import secrets
import threading
from collections.abc import Generator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from vidhi.core.interview_usage import InterviewUsage, Point, read_report, total_usage

# The request header that carries this run's key, so no other program can add to the numbers.
KEY_HEADER = "x-vidhi-key"
# A report is a few thousand bytes; anything near this is not one of ours.
LARGEST_REPORT = 5_000_000
# Report often, so little is lost if Claude Code is stopped without closing properly.
REPORT_EVERY_MS = 10_000


class UsageCounter:
    """Keeps the amounts from the reports of one run. env holds the settings that make Claude Code
    send them; it is empty when counting could not start."""

    def __init__(self) -> None:
        """Start with no reports."""
        self.env: dict[str, str] = {}
        self._points: list[Point] = []
        self._problem = ""

    def add(self, body: bytes) -> None:
        """Keep the amounts of one report. One bad report makes the whole run unknown."""
        try:
            self._points.extend(read_report(body))
        except ValueError:
            self.fail("a report from Claude Code could not be read")

    def fail(self, problem: str) -> None:
        """Note why the numbers cannot be trusted."""
        self._problem = problem

    def usage(self) -> InterviewUsage:
        """What was used, or why that is not known."""
        if self._problem:
            return InterviewUsage(problem=self._problem)
        return total_usage(self._points)


@contextmanager
def count_usage() -> Generator[UsageCounter]:
    """Receive reports while the block runs. A failure to start never stops the block."""
    counter = UsageCounter()
    key = secrets.token_hex(16)
    try:
        server = ThreadingHTTPServer(("127.0.0.1", 0), _handler(counter, key))
    except OSError:
        counter.fail("the counting could not start")
        yield counter
        return
    # Closing then waits for a report that is still being read.
    server.daemon_threads = False
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    counter.env = _claude_settings(server.server_port, key)
    try:
        yield counter
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def _claude_settings(port: int, key: str) -> dict[str, str]:
    """The settings that make Claude Code send its usage, and nothing else, to this computer."""
    return {
        "CLAUDE_CODE_ENABLE_TELEMETRY": "1",
        "OTEL_METRICS_EXPORTER": "otlp",
        "OTEL_LOGS_EXPORTER": "none",
        "OTEL_TRACES_EXPORTER": "none",
        "OTEL_EXPORTER_OTLP_PROTOCOL": "http/json",
        "OTEL_EXPORTER_OTLP_ENDPOINT": f"http://127.0.0.1:{port}",
        "OTEL_EXPORTER_OTLP_HEADERS": f"{KEY_HEADER}={key}",
        "OTEL_EXPORTER_OTLP_METRICS_TEMPORALITY_PREFERENCE": "delta",
        "OTEL_METRIC_EXPORT_INTERVAL": str(REPORT_EVERY_MS),
        "OTEL_METRICS_INCLUDE_ACCOUNT_UUID": "false",
    }


def _handler(counter: UsageCounter, key: str) -> type[BaseHTTPRequestHandler]:
    """The request handler that passes this run's reports to the counter."""

    class Handler(BaseHTTPRequestHandler):
        """Takes one report."""

        # Give up on a sender that stops halfway.
        timeout = 5

        def do_POST(self) -> None:
            """Check the run's key and the size, then keep the report's amounts."""
            if not secrets.compare_digest(self.headers.get(KEY_HEADER, "").encode(), key.encode()):
                self._answer(403)
                return
            length = self.headers.get("Content-Length", "")
            if not length.isdigit() or int(length) > LARGEST_REPORT:
                counter.fail("a report from Claude Code could not be read")
                self._answer(413)
                return
            body = self.rfile.read(int(length))
            # A company's settings can add other reports, which say nothing about tokens.
            if self.path == "/v1/metrics":
                counter.add(body)
            self._answer(200)

        def _answer(self, status: int) -> None:
            """Reply with an empty result."""
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"{}")

        def log_message(self, format: str, *args: object) -> None:
            """Keep the server quiet: the terminal belongs to the interview."""

    return Handler
