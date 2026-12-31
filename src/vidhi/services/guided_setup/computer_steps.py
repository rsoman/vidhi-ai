"""The steps for the computer itself: the `vidhi` command, the programs and the sign-ins."""

from collections.abc import Mapping

from vidhi.core.guided_setup import DONE, INSTALL, TOOLS, Found, State, Step, older
from vidhi.services.guided_setup.context import Context


class CommandStep:
    """The `vidhi` command that runs the harness's tools."""

    id = "command"
    title = "the vidhi command"

    def __init__(self, context: Context) -> None:
        """Keep what the step reads."""
        self.context = context

    def look(self, answers: Mapping[str, str]) -> Found:
        """Done when the command file is there."""
        if self.context.computer.has_launcher():
            return DONE
        return Found(
            State.CAN_DO,
            "Set up the `vidhi` command, so you can run the harness's tools by name.",
        )

    def apply(self, answers: Mapping[str, str]) -> str:
        """Write the command file."""
        return self.context.computer.write_launcher(self.context.version)


class ToolsStep:
    """The programs the harness needs."""

    id = "tools"
    title = "tools"

    def __init__(self, context: Context) -> None:
        """Keep what the step reads."""
        self.context = context

    def look(self, answers: Mapping[str, str]) -> Found:
        """Name every program that is missing or too old, with how to install it."""
        computer = self.context.computer
        install = INSTALL.get(computer.system, INSTALL["Linux"])
        problems: list[str] = []
        for tool, oldest in TOOLS.items():
            version = computer.version(tool)
            if version is None:
                problems.append(f"Missing: {tool}. Install it with: {install[tool]}")
            elif oldest and older(version, oldest):
                problems.append(
                    f"Too old: {tool} {version}, {oldest} or later is needed. Install it with: "
                    f"{install[tool]}"
                )
        if not problems:
            return DONE
        problems.append("Then open a new terminal and run `vidhi init` again.")
        return Found(State.OWNER, "\n".join(problems))

    def apply(self, answers: Mapping[str, str]) -> str:
        """The owner installs programs, so there is nothing to make."""
        return ""


class SignInStep:
    """One sign-in, done by the owner in the browser."""

    def __init__(self, step_id: str, title: str, command: tuple[str, ...], signed_in: bool) -> None:
        """Keep the command that signs in and whether it is needed."""
        self.id, self.title = step_id, title
        self.command, self.signed_in = command, signed_in

    def look(self, answers: Mapping[str, str]) -> Found:
        """Done when signed in, else the command to run."""
        if self.signed_in:
            return DONE
        shown = " ".join(self.command)
        return Found(
            State.OWNER,
            f"Not signed in. Run `{shown}` in a terminal and approve it in the browser.",
            command=self.command,
        )

    def apply(self, answers: Mapping[str, str]) -> str:
        """Only the owner can sign in."""
        return ""


def computer_steps(context: Context) -> list[Step]:
    """The computer's steps in order. The sign-ins are read only after the programs are there."""
    return [
        CommandStep(context),
        ToolsStep(context),
        _GitHubSignIn(context),
        _ClaudeSignIn(context),
    ]


class _GitHubSignIn:
    """The sign-in of GitHub's own tool."""

    id = "github-sign-in"
    title = "GitHub sign-in"

    def __init__(self, context: Context) -> None:
        """Keep what the step reads."""
        self.context = context

    def look(self, answers: Mapping[str, str]) -> Found:
        """Ask GitHub's tool whether someone is signed in."""
        signed_in = self.context.computer.succeeds(("gh", "auth", "status"))
        step = SignInStep(self.id, self.title, ("gh", "auth", "login"), signed_in)
        return step.look(answers)

    def apply(self, answers: Mapping[str, str]) -> str:
        """Only the owner can sign in."""
        return ""


class _ClaudeSignIn:
    """Claude Code's sign-in, or an API key."""

    id = "claude-sign-in"
    title = "Claude sign-in"

    def __init__(self, context: Context) -> None:
        """Keep what the step reads."""
        self.context = context

    def look(self, answers: Mapping[str, str]) -> Found:
        """Ask the harness whether a team run could sign in."""
        problem = self.context.claude_problem()
        step = SignInStep(self.id, self.title, ("claude", "auth", "login"), not problem)
        found = step.look(answers)
        if found.state is State.DONE:
            return found
        return Found(State.OWNER, f"{problem}\n{found.text}", command=found.command)

    def apply(self, answers: Mapping[str, str]) -> str:
        """Only the owner can sign in."""
        return ""
