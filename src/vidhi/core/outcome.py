"""What a harness command has to say and how it ends, kept apart from printing it."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Line:
    """One line of output: its text, and whether it belongs on stderr (errors) or stdout."""

    text: str
    error: bool = False


@dataclass
class Outcome:
    """The lines a command prints and the exit code it ends with."""

    code: int = 0
    lines: list[Line] = field(default_factory=list[Line])
    # What the team said last in a run, already safe to show. Empty when the team did not run.
    last_message: str = ""
    # Whether a comment on GitHub already tells the owner why the step stopped.
    owner_told: bool = False

    def say(self, text: str) -> None:
        """Add a normal line, for stdout."""
        self.lines.append(Line(text))

    def warn(self, text: str) -> None:
        """Add an error or warning line, for stderr."""
        self.lines.append(Line(text, error=True))

    def include(self, other: "Outcome") -> None:
        """Add another result's lines after these, keeping this exit code."""
        self.lines.extend(other.lines)
        self.owner_told = self.owner_told or other.owner_told

    @property
    def stdout(self) -> str:
        """The normal lines as print would write them, each ending in a newline."""
        return "".join(line.text + "\n" for line in self.lines if not line.error)

    @property
    def stderr(self) -> str:
        """The error lines as print would write them to stderr, each ending in a newline."""
        return "".join(line.text + "\n" for line in self.lines if line.error)
