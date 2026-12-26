"""Speaks to the proxy's socket from inside the container."""

import base64
import http.client
import json
import socket

from vidhi.core.box_commands import BoxAnswer, BoxCall

# Longer than the longest command outside may take.
WAIT = 60 * 60


class _Socket(http.client.HTTPConnection):
    """An HTTP connection over a socket file."""

    def __init__(self, path: str) -> None:
        """Remember which socket to use."""
        super().__init__("harness", timeout=WAIT)
        self.path = path

    def connect(self) -> None:
        """Connect to the socket file."""
        self.sock = socket.socket(getattr(socket, "AF_UNIX", socket.AF_INET))
        self.sock.settimeout(WAIT)
        self.sock.connect(self.path)


def run_outside(path: str, call: BoxCall) -> BoxAnswer:
    """Ask the harness to run the command, or raise OSError with the reason it did not."""
    body = json.dumps(
        {
            "program": call.program,
            "args": list(call.args),
            "input": call.input,
            "branch": call.branch,
            "head": call.head,
            "bundle": base64.b64encode(call.bundle).decode("ascii"),
        }
    ).encode()
    connection = _Socket(path)
    try:
        connection.request("POST", "/harness", body)
        reply = connection.getresponse()
        said = reply.read().decode("utf-8", "replace")
        if reply.status != 200:
            raise OSError(said)
        data = json.loads(said)
        return BoxAnswer(data["code"], data["out"], data["err"])
    except (http.client.HTTPException, ValueError, KeyError) as error:
        raise OSError(f"The harness gave no usable answer: {error!r}") from error
    finally:
        connection.close()
