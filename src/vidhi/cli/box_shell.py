"""The wrapper Claude Code starts for each shell command of a step with a container."""

import sys
from pathlib import Path

from vidhi.services.box_shell import run_line


def main() -> None:
    """Run the line given after the container's folder."""
    folder, line = sys.argv[1], sys.argv[2]
    sys.exit(run_line(Path(folder), line))


if __name__ == "__main__":
    main()
