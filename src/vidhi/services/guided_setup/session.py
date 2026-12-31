"""What `vidhi init` can do, for the terminal and the chat alike: say where setup is, make the
step that was shown, and run the command a step names."""

from collections.abc import Mapping
from dataclasses import dataclass, replace

from vidhi.core.guided_setup import Question, State, StepFailed, Walk, shown_code, walk
from vidhi.services.existing_code import has_existing_code
from vidhi.services.guided_setup.context import Context
from vidhi.services.guided_setup.pulls import open_setup_pull
from vidhi.services.guided_setup.steps import project_problem, setup_steps
from vidhi.services.setup_files import SetupError

GUIDE = "docs/setup-guide.md"
RESTART = "Open a new terminal and restart Claude Code, so they see the new settings."


@dataclass(frozen=True)
class StepView:
    """The step to deal with now, as it is shown. The code stands for exactly what was shown."""

    id: str
    title: str
    state: State
    text: str
    command: tuple[str, ...]
    questions: tuple[Question, ...]
    code: str
    page: str = ""


@dataclass(frozen=True)
class Status:
    """Where setup is. The summary is given once no step is left; the message says what the last
    change did. failed marks a change that did not work; changed means nothing was done because
    the step is no longer what was shown."""

    done: tuple[str, ...]
    left: tuple[str, ...]
    step: StepView | None
    summary: str = ""
    message: str = ""
    failed: bool = False
    changed: bool = False


@dataclass(frozen=True)
class Refusal:
    """Why setup may not run at all, and the exit code for it."""

    message: str
    code: int


def refusal(context: Context) -> Refusal | None:
    """Why setup may not run here, or None."""
    if context.environ.get("HARNESS_ROLE"):
        return Refusal("vidhi init does not run inside a team run (HARNESS_ROLE is set).", 2)
    problem = project_problem(context)
    return Refusal(problem, 1) if problem else None


def status(context: Context, answers: Mapping[str, str]) -> Status:
    """Where setup is now. It only reads."""
    return _status(context, walk(setup_steps(context), answers))


def apply(
    context: Context, step_id: str, code: str, answers: Mapping[str, str], *, agreed: bool = True
) -> Status:
    """Make the step, but only if the owner agreed and it is still what was shown."""
    found = walk(setup_steps(context), answers)
    if not agreed:
        return _status(context, found, "Nothing changed: the owner has not said yes.", True)
    if found.current is None:
        return _not_shown(context, found)
    step, now = found.current
    if step.id != step_id or now.state is not State.CAN_DO or shown_code(step.id, now) != code:
        return _not_shown(context, found)
    try:
        message = step.apply(answers)
    except StepFailed as failed:
        return _status(context, walk(setup_steps(context), answers), str(failed), True)
    after = walk(setup_steps(context), answers)
    again = after.current
    # The same step showing something else has moved on; only the very same thing did not take.
    if again and again[1].state is State.CAN_DO and shown_code(again[0].id, again[1]) == code:
        message = f"{message}\nThe change did not take. See {context.guide('')}"
        return _status(context, after, message, True)
    return _status(context, after, message)


def run_command(context: Context, step_id: str, answers: Mapping[str, str]) -> None:
    """Run the command, or open the page, of the current step. Nothing else is run or opened."""
    found = walk(setup_steps(context), answers)
    if not found.current or found.current[0].id != step_id:
        return
    now = found.current[1]
    if now.command:
        context.computer.run_in_terminal(now.command)
    if now.page:
        context.computer.open_page(now.page)


def stopped(done: tuple[str, ...]) -> str:
    """What to say when the owner stops. Nothing is undone."""
    return (
        f"Stopped. Done: {', '.join(done) or 'nothing yet'}.\nRun `vidhi init` again to carry on, "
        f"or follow the setup guide ({GUIDE}) by hand."
    )


_NOT_SHOWN = "Nothing changed: this is not what was shown. Show the step again."


def _not_shown(context: Context, found: Walk) -> Status:
    """Nothing was done, because this is not what was shown."""
    return replace(_status(context, found, _NOT_SHOWN, True), changed=True)


def _status(context: Context, found: Walk, message: str = "", failed: bool = False) -> Status:
    """A walk through the steps as the answer of an operation."""
    if found.current is None:
        summary = _summary(context, found)
        return Status(found.done, found.left, None, summary, message, failed)
    step, now = found.current
    code = shown_code(step.id, now)
    view = StepView(
        step.id, step.title, now.state, now.text, now.command, now.questions, code, now.page
    )
    return Status(found.done, found.left, view, "", message, failed)


def _summary(context: Context, found: Walk) -> str:
    """What was done, what is left and what to do next."""
    lines = ["Set up.", f"Done: {', '.join(found.done)}."]
    lines += [f"Left to do: {text}" for text in found.left]
    lines.append(f"Next: {_next(context)}")
    lines.append(RESTART)
    return "\n".join(lines)


def _next(context: Context) -> str:
    """The first thing to do after setup."""
    try:
        pull = open_setup_pull(context) if context.repository else None
    except SetupError:
        pull = None
    if pull:
        return f"review and merge the setup pull request: {pull.url}"
    if has_existing_code(context.root):
        return "describe what exists, one area at a time: `vidhi harness-step onboard`."
    return "open an issue that says what to build."
