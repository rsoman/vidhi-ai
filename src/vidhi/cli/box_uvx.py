"""Stands in for uvx inside the team's container, which downloads nothing to run a command.

uvx --from <plugin folder> harness-rules show qa
"""

import os
import shutil
import sys
from pathlib import Path

from vidhi.cli import box_client
from vidhi.cli.output import fail
from vidhi.core.box_commands import runs_outside


def main() -> None:
    """Run a harness command here, or ask the harness to run it outside."""
    words = sys.argv[1:]
    here = Path(sys.executable).parent
    if words[:1] == ["--from"] and words[2:] and words[2].startswith("harness-"):
        program, args = words[2], words[3:]
        if runs_outside(program, tuple(args)):
            sys.argv = ["box_client", program, *args]
            box_client.main()
            return
        os.execv(here / program, [program, *args])  # noqa: S606 (a harness command, no shell)
    # Anything else is for the project's own uvx, further along the path.
    own = Path(sys.argv[0]).resolve().parent
    others = [part for part in os.get_exec_path() if Path(part).resolve() != own]
    real = shutil.which("uvx", path=os.pathsep.join(others))
    if not real:
        fail("This container has no uvx of its own; only the harness's commands run here.", 127)
    os.execv(real, ["uvx", *words])  # noqa: S606 (the image's own uvx, no shell)
