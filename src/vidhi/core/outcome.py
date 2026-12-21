"""What a harness command has to say and how it ends, kept apart from printing it.

Services build an `Outcome` instead of calling print or sys.exit, so they can be read and tested
as plain functions. Only the cli layer turns an Outcome into output and an exit code
(vidhi.cli.output.finish), which keeps every message on the same stream as before.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Line:
    """One line of output: its text, and whether it belongs on stderr (errors) or stdout."""

    text: str
    error: bool = False


@dataclass
class Outcome:
    """The lines a command prints, in order, and the exit code it ends with.

    It is mutable on purpose: a service adds lines as it goes (`say`, `warn`) and sets the code
    once it knows the result, the way the old code printed as it went.
    """

    code: int = 0
    lines: list[Line] = field(default_factory=list[Line])
    # What the team said last in a run, already safe to show. Empty when the team did not run.
    last_message: str = ""

    def say(self, text: str) -> None:
        """Add a normal line, for stdout."""
        self.lines.append(Line(text))

    def warn(self, text: str) -> None:
        """Add an error or warning line, for stderr."""
        self.lines.append(Line(text, error=True))

    def include(self, other: "Outcome") -> None:
        """Add another outcome's lines after these, keeping this outcome's code.

        Used when one service runs another (a step applies the owner's commands first) and both
        have something to say.
        """
        self.lines.extend(other.lines)

    @property
    def stdout(self) -> str:
        """The normal lines as print would write them, each ending in a newline."""
        return "".join(line.text + "\n" for line in self.lines if not line.error)

    @property
    def stderr(self) -> str:
        """The error lines as print would write them to stderr, each ending in a newline."""
        return "".join(line.text + "\n" for line in self.lines if line.error)
