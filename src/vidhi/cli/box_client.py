"""Stands in, inside the container, for the commands that the harness runs outside it.

python -m vidhi.cli.box_client harness-ledger show 7
"""

import subprocess
import sys
from pathlib import Path

from vidhi.adapters.door_client import run_outside
from vidhi.adapters.git import uncommitted_files
from vidhi.adapters.git_branch import current_branch
from vidhi.adapters.git_bundle import make_bundle
from vidhi.cli.output import fail
from vidhi.config.env import door_socket
from vidhi.core.box_commands import (
    BUNDLE_SENT_LIMIT,
    EARLY_CHECKS,
    NEEDS_COMMITS,
    BoxCall,
    command_key,
    takes_input,
)
from vidhi.core.new_tests_report import not_committed

TOO_LARGE = "The new commits are too large to push from the container (the limit is {} MB)."


def main() -> None:
    """Send the command to the harness and show what it answered."""
    program, args = sys.argv[1] if sys.argv[1:] else "", tuple(sys.argv[2:])
    path = door_socket()
    if not path:
        fail("VIDHI_DOOR is not set: this command only works inside the container.", 2)
    try:
        branch, head, bundle = "", "", b""
        # The harness's copy holds only commits, so work not committed is looked for here.
        if command_key(program, args) in EARLY_CHECKS:
            left = uncommitted_files(Path.cwd())
            if left:
                fail(not_committed(left), 1)
        if command_key(program, args) in NEEDS_COMMITS:
            branch, head, bundle = make_bundle(Path.cwd())
            if len(bundle) > BUNDLE_SENT_LIMIT:
                fail(TOO_LARGE.format(BUNDLE_SENT_LIMIT // (1024 * 1024)), 2)
        else:
            branch = current_branch(Path.cwd())
        text = sys.stdin.read() if takes_input(program, args) else ""
        answer = run_outside(path, BoxCall(program, args, text, branch, head, bundle))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        fail(f"The harness did not run the command: {error}", 2)
    sys.stdout.write(answer.out)
    sys.stderr.write(answer.err)
    sys.exit(answer.code)


if __name__ == "__main__":
    main()
