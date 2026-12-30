"""A stand-in for the model, so the real Claude Code can be driven with no sign-in."""

import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

# Written in a planned call where a place of the step belongs, with the words that tell the place.
PLACES = {
    "$WORK": r"working directory: ([^\\\"\s]+)",
    "$TEMP": r"Its temporary folder is ([^\\\"\s;]+);",
    "$SETTINGS": r"settings are the files in ([^\\\"\s]+)\. Read",
    "$SAVED": r"saved to: ([^\\\"\s]+)",
    "$TASK": r"written to: ([^\\\"\s]+\.output)",
}
WORK, TEMP, SETTINGS, SAVED, TASK = PLACES
STREAM = "text/event-stream"
Call = tuple[str, dict[str, Any]]


class Model:
    """Answers each turn with the next planned tool call, and keeps every request."""

    def __init__(self) -> None:
        """Start listening on a free local port."""
        self.plan: list[Call] = []
        self.requests: list[str] = []
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _handler(self))
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        """Stop listening."""
        self.server.shutdown()
        self.server.server_close()

    def answer(self, body: dict[str, Any]) -> str:
        """The reply to one request: a tool call while the plan lasts, then the word done."""
        turn = sum(1 for each in body.get("messages", []) if each["role"] == "assistant")
        call = self.plan[turn] if body.get("tools") and turn < len(self.plan) else None
        if call:
            given = json.loads(_with_places(json.dumps(call[1]), json.dumps(body)))
            start = {"type": "tool_use", "id": call_id(turn), "name": call[0], "input": {}}
            delta = {"type": "input_json_delta", "partial_json": json.dumps(given)}
        else:
            start = {"type": "text", "text": ""}
            delta = {"type": "text_delta", "text": "done"}
        return _stream(body.get("model"), turn, start, delta, "tool_use" if call else "end_turn")


def _with_places(planned: str, told: str) -> str:
    """The planned call with each place filled in from what Claude Code has said so far."""
    for name, words in PLACES.items():
        found = re.search(words, told, re.IGNORECASE)
        planned = planned.replace(name, found[1] if found else "/not-told")
    return planned


def call_id(turn: int) -> str:
    """The name of the tool call made in this turn."""
    return f"toolu_{turn}"


def _stream(model: object, turn: int, start: dict, delta: dict, stop: str) -> str:
    """One reply in the form the model's service sends it."""
    message = {"id": f"msg_{turn}", "type": "message", "role": "assistant", "content": []}
    message |= {"model": model, "stop_reason": None, "stop_sequence": None}
    message["usage"] = {"input_tokens": 1, "output_tokens": 1}
    ended = {"stop_reason": stop, "stop_sequence": None}
    events = [
        ("message_start", {"message": message}),
        ("content_block_start", {"index": 0, "content_block": start}),
        ("content_block_delta", {"index": 0, "delta": delta}),
        ("content_block_stop", {"index": 0}),
        ("message_delta", {"delta": ended, "usage": {"output_tokens": 1}}),
        ("message_stop", {}),
    ]
    return "".join(
        f"event: {name}\ndata: {json.dumps({'type': name, **data})}\n\n" for name, data in events
    )


def _handler(model: Model) -> type[BaseHTTPRequestHandler]:
    """The web handler that serves this model."""

    class Handler(BaseHTTPRequestHandler):
        """Serves one request of Claude Code."""

        def log_message(self, format: str, *args: Any) -> None:
            """Print nothing."""

        def do_GET(self) -> None:
            """Nothing is there to read."""
            self.send("{}", "application/json", 404)

        do_HEAD = do_GET

        def do_POST(self) -> None:
            """Keep the request and answer it."""
            raw = self.rfile.read(int(self.headers.get("content-length") or 0))
            try:
                body = json.loads(raw)
            except ValueError:
                return self.send("{}", "application/json", 404)
            model.requests.append(raw.decode("utf-8", "replace"))
            if "count_tokens" in self.path:
                return self.send('{"input_tokens": 1}', "application/json")
            return self.send(model.answer(body), STREAM)

        def send(self, text: str, kind: str, code: int = 200) -> None:
            """Send one reply."""
            data = text.encode()
            self.send_response(code)
            self.send_header("content-type", kind)
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

    return Handler
