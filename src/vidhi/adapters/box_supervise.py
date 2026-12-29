"""Runs one command inside the team's container and ends it when the caller goes away.

Its own text is handed to the container's Python, so it may use only the standard library. The
caller keeps this program's input open. When that input closes, the caller is gone, however it
ended, and everything the command started is ended too.
"""

import os
import signal
import subprocess
import sys
import threading
from pathlib import Path


def main(line: str, started: str) -> int:
    """Note that the command started, run it and give its exit code."""
    Path(started).touch()
    child = subprocess.Popen(  # noqa: S603 (the team's own command, inside its container)
        ["bash", "-c", line],  # noqa: S607 (the image's own shell)
        stdin=subprocess.DEVNULL,
        start_new_session=True,
    )

    def end_when_alone() -> None:
        """Wait for the input to close, then end the command and what it started."""
        while os.read(0, 4096):
            pass
        os.killpg(child.pid, signal.SIGKILL)

    threading.Thread(target=end_when_alone, daemon=True).start()
    code = child.wait()
    return 128 - code if code < 0 else code


if __name__ == "__main__":
    # A plain exit would wait on the thread that is still reading.
    os._exit(main(sys.argv[1], sys.argv[2]))
