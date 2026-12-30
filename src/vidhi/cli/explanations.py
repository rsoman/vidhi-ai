"""harness-explanations: the engineer's own run of the check of explanations. It posts nothing.

uv run harness-explanations check <pr>
"""

from vidhi.config.wiring import client_for as client_for


def main() -> None:
    """Run the check and print what has no explanation."""
    raise NotImplementedError


if __name__ == "__main__":
    main()
