"""The steps for the computer itself: the `vidhi` command, the programs and the sign-ins."""

from collections.abc import Callable, Mapping

from vidhi.core.guided_setup import DONE, INSTALL, TOOLS, Found, State, Step, StepFailed, older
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
            "Set up the `vidhi` command, so you can run the harness's tools by name. It writes a "
            "small file in .local/bin of your home folder and adds that folder to your PATH if "
            "needed.",
        )

    def apply(self, answers: Mapping[str, str]) -> str:
        """Write the command file."""
        try:
            return self.context.computer.write_launcher(self.context.version)
        except OSError as error:
            raise StepFailed(f"Could not write the vidhi command: {error}") from error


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

    def __init__(
        self, step_id: str, title: str, command: tuple[str, ...], problem: Callable[[], str]
    ) -> None:
        """Keep the command that signs in and how to tell why it is needed."""
        self.id, self.title = step_id, title
        self.command, self.problem = command, problem

    def look(self, answers: Mapping[str, str]) -> Found:
        """Done when there is no problem, else the problem and the command to run."""
        problem = self.problem()
        if not problem:
            return DONE
        shown = " ".join(self.command)
        return Found(
            State.OWNER,
            f"{problem}\nIf you are not signed in, run `{shown}` in a terminal and approve it in "
            "the browser.",
            command=self.command,
        )

    def apply(self, answers: Mapping[str, str]) -> str:
        """Only the owner can sign in."""
        return ""


def computer_steps(context: Context) -> list[Step]:
    """The computer's steps in order. The sign-ins are read only after the programs are there."""

    def github_problem() -> str:
        """Why GitHub's tool cannot be used, or ""."""
        status = context.computer.output(("gh", "auth", "status"))
        if status is None:
            return "Not signed in to GitHub."
        if "Token scopes" in status and "'workflow'" not in status:
            return (
                "Your GitHub sign-in may not write workflow files. Run "
                "`gh auth refresh -s workflow`."
            )
        return ""

    return [
        CommandStep(context),
        ToolsStep(context),
        SignInStep("github-sign-in", "GitHub sign-in", ("gh", "auth", "login"), github_problem),
        SignInStep(
            "claude-sign-in",
            "Claude sign-in",
            ("claude", "auth", "login"),
            context.claude_problem,
        ),
    ]
