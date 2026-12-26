"""Runs inside the team's container: gives a local address for the proxy's socket.

python -m vidhi.adapters.box_forward <port> <socket file>
"""

import socket
import sys
import threading

from vidhi.adapters.door_connections import copy_both_ways


def serve(port: int, path: str) -> None:
    """Pass every connection to the local port on to the socket, until the container ends."""
    with socket.create_server(("127.0.0.1", port)) as server:
        while True:
            client, _ = server.accept()
            threading.Thread(target=_pass_on, args=(client, path), daemon=True).start()


def _pass_on(client: socket.socket, path: str) -> None:
    """Join one connection to the proxy."""
    with client, socket.socket(getattr(socket, "AF_UNIX", socket.AF_INET)) as out:
        out.connect(path)
        copy_both_ways(client, out)


if __name__ == "__main__":
    serve(int(sys.argv[1]), sys.argv[2])
