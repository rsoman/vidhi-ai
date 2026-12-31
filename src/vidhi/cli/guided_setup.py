"""`vidhi init`: walks the owner through setting up, in a terminal or for Claude Code.

In a terminal it asks and makes each change itself. With --chat it shows one step as data and ends,
so that Claude Code can ask the owner and run it again with the answer.
"""

import argparse
import io
import json
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from vidhi.adapters.app_token import AppTokenError, installed_app_slug
from vidhi.adapters.computer import this_computer
from vidhi.adapters.github_cli import AppCheckError, GhCli
from vidhi.cli.setup_images import ImageSetup
from vidhi.config.env import environment, generic_dir
from vidhi.core.guided_setup import Found, State, Step, StepFailed, Walk, shown_code, walk
from vidhi.core.run_record import vidhi_version
from vidhi.services.existing_code import has_existing_code
from vidhi.services.guided_setup import Context, setup_steps, version_problem
from vidhi.services.setup_files import git_toplevel, template_dir
from vidhi.services.sign_in import run_sign_in

GUIDE = "docs/setup-guide.md"
RESTART = "Open a new terminal and restart Claude Code, so they see the new settings."


def _parser() -> argparse.ArgumentParser:
    """The flags, all for the chat way. A terminal run needs none."""
    parser = argparse.ArgumentParser(prog="vidhi init", description="Set the harness up.")
    parser.add_argument("--chat", action="store_true", help="show one step as data and end")
    parser.add_argument("--answer", action="append", default=[], help="key=value, for --chat")
    parser.add_argument("--apply", help="the step to make, for --chat")
    parser.add_argument("--code", help="the code shown with that step")
    parser.add_argument("--yes", action="store_true", help="the owner said yes")
    return parser


def run(argv: list[str], *, context: Context, out: TextIO, ask: Callable[[str], str]) -> int:
    """The whole command. Exit 0 finished or stopped by the owner, 1 something failed, 2 it may
    not run here."""
    try:
        args = _parser().parse_args(argv)
    except SystemExit as stop:
        return int(stop.code or 0)
    if context.environ.get("HARNESS_ROLE"):
        out.write("vidhi init does not run inside a team run (HARNESS_ROLE is set).\n")
        return 2
    problem = version_problem(context)
    if problem:
        out.write(problem + "\n")
        return 1
    if args.chat or args.apply:
        return _chat(args, context, out)
    return _Terminal(context, out, ask).run()


class _Terminal:
    """The run in the owner's terminal."""

    def __init__(self, context: Context, out: TextIO, ask: Callable[[str], str]) -> None:
        """Hold the answers and what was already said."""
        self.context, self.out, self.ask = context, out, ask
        self.answers: dict[str, str] = {}
        self.done: list[str] = []
        self.left: list[str] = []
        self.last = ""
        # The changes already made, to notice one that did not take.
        self.made: set[str] = set()

    def run(self) -> int:
        """Deal with one step after another until none is left or the owner stops."""
        try:
            while True:
                found = walk(setup_steps(self.context), self.answers)
                self._say_done(found)
                if found.current is None:
                    self.out.write(_summary(self.context, found))
                    return 0
                code = self._step(*found.current)
                if code is not None:
                    return code
        except (KeyboardInterrupt, EOFError):
            return self._stopped()

    def _say_done(self, found: Walk) -> None:
        """Name each step the first time it is seen to be done."""
        for title in found.done:
            if title not in self.done:
                self.done.append(title)
                self.out.write(f"Done: {title}.\n")
        for text in found.left:
            if text not in self.left:
                self.left.append(text)
                self.out.write(f"Left to do: {text}\n")

    def _step(self, step: Step, found: Found) -> int | None:
        """Ask, make or wait for one step. A number ends the run."""
        again = "Not done yet. " if self.last == step.id and found.state is State.OWNER else ""
        self.last = step.id
        self.out.write(f"\n{step.title}\n{again}{found.text}\n")
        if found.state is State.ASK:
            for question in found.questions:
                self.answers[question.key] = self._answer(question.label, question.default)
            return None
        if found.state is State.CAN_DO:
            if step.id in self.made:
                self.out.write(f"The change did not take. See {self.context.guide('')}\n")
                return 1
            return self._make(step)
        return self._wait(found)

    def _answer(self, label: str, default: str | None) -> str:
        """One answer, asked again while it is empty and nothing is suggested."""
        shown = f"{label} [{default}]: " if default is not None else f"{label}: "
        while True:
            answer = self.ask(shown).strip() or default
            if answer:
                return answer

    def _make(self, step: Step) -> int | None:
        """Make a change on the owner's yes."""
        if self.ask("Do this? [y/N]: ").strip().lower() not in ("y", "yes"):
            return self._stopped()
        try:
            self.out.write(step.apply(self.answers) + "\n")
        except StepFailed as failed:
            self.out.write(f"{failed}\n")
            return 1
        self.made.add(step.id)
        return None

    def _wait(self, found: Found) -> int | None:
        """Wait while the owner does their part, running the command for them if they like."""
        if found.command:
            shown = " ".join(found.command)
            if self.ask(f"Run `{shown}` now? [y/N]: ").strip().lower() in ("y", "yes"):
                self.context.computer.run_in_terminal(found.command)
                return None
        if self.ask("Press Enter when done, or type q to stop: ").strip().lower() == "q":
            return self._stopped()
        return None

    def _stopped(self) -> int:
        """Say what was done. Nothing is undone."""
        done = ", ".join(self.done) or "nothing yet"
        self.out.write(
            f"\nStopped. Done: {done}.\nRun `vidhi init` again to carry on, or follow the "
            f"setup guide ({GUIDE}) by hand.\n"
        )
        return 0


def _summary(context: Context, found: Walk) -> str:
    """What was done, what is left and what to do next."""
    lines = ["\nSet up.", f"Done: {', '.join(found.done)}."]
    lines += [f"Left to do: {text}" for text in found.left]
    lines.append(f"Next: {_next(context)}")
    lines.append(RESTART)
    return "\n".join(lines) + "\n"


def _next(context: Context) -> str:
    """The first thing to do after setup."""
    if has_existing_code(context.root):
        return "describe what exists, one area at a time: `vidhi harness-step onboard`."
    return "open an issue that says what to build."


def _chat(args: argparse.Namespace, context: Context, out: TextIO) -> int:
    """Make the step named by --apply if it is still what was shown, then show the current one."""
    answers = dict(item.split("=", 1) for item in args.answer if "=" in item)
    message = ""
    found = walk(setup_steps(context), answers)
    if args.apply and found.current is not None:
        step, shown = found.current
        same = step.id == args.apply and shown_code(step.id, shown) == args.code
        if not args.yes:
            message = "Nothing changed: the owner has not said yes."
        elif not same or shown.state is not State.CAN_DO:
            message = "Nothing changed: this is not what was shown. Show the step again."
        else:
            try:
                message = step.apply(answers)
            except StepFailed as failed:
                message = str(failed)
            found = walk(setup_steps(context), answers)
    json.dump(_as_data(context, found, message), out)
    out.write("\n")
    return 0


def _as_data(context: Context, found: Walk, message: str) -> dict[str, object]:
    """One step as data for Claude Code, or the closing summary."""
    data: dict[str, object] = {
        "message": message,
        "done": list(found.done),
        "left": list(found.left),
        "step": None,
    }
    if found.current is None:
        data["summary"] = _summary(context, found)
        return data
    step, shown = found.current
    data["step"] = {
        "id": step.id,
        "title": step.title,
        "state": shown.state.value,
        "text": shown.text,
        "command": " ".join(shown.command),
        "questions": [
            {"key": q.key, "label": q.label, "default": q.default} for q in shown.questions
        ],
        "code": shown_code(step.id, shown),
    }
    return data


@dataclass
class _Silent:
    """Answers the image questions with the chosen image and every suggestion."""

    image: str
    out: TextIO
    no_input: bool = True

    def text(self, label: str, flag: str, given: str | None, default: str | None) -> str:
        """The chosen image for the image question, else the suggestion."""
        return given or default or "none"

    def confirm(self, prompt: str, yes: bool) -> bool:
        """Yes: all of it is shown to the owner before anything is written."""
        return True


def _images(root: Path, image: str) -> str:
    """Write the test images, install commands and package sites, and return what was said."""
    said = io.StringIO()
    ImageSetup(_Silent(image, said), root, None, yes=True).run(image, [])
    return said.getvalue()


def _app_slug(repository: str, environ: Mapping[str, str]) -> str:
    """The installed App's name, or AppCheckError saying why it cannot be read."""
    try:
        slug = installed_app_slug(environ, repository)
    except AppTokenError as error:
        raise AppCheckError(str(error)) from None
    if slug is None:
        raise AppCheckError("The computer has no key file for the agent App.")
    return slug


def main(argv: list[str] | None = None) -> None:
    """Console entry point `init`, run in the project folder."""
    cwd = Path.cwd()
    environ = environment()
    template, rules = template_dir(), generic_dir()
    if template is None or rules is None:
        sys.exit("This vidhi package has no project template or rules: reinstall it.")
    context = Context(
        root=git_toplevel(cwd) or cwd,
        gh=GhCli(),
        computer=this_computer(),
        environ=environ,
        version=vidhi_version(),
        template_dir=template,
        rules_dir=rules,
        claude_problem=lambda: run_sign_in(environ).problem,
        app_slug=_app_slug,
        images=_images,
    )
    sys.exit(
        run(sys.argv[1:] if argv is None else argv, context=context, out=sys.stdout, ask=input)
    )
