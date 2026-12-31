"""`vidhi init`: walks the owner through setting up, in a terminal or for Claude Code.

In a terminal it asks and makes each change itself. With --chat it shows one step as data and ends,
so that Claude Code can ask the owner and run it again with the answer.
"""

import argparse
import io
import json
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from vidhi.cli.setup_images import ImageSetup
from vidhi.config.env import environment, generic_dir
from vidhi.config.wiring import owner_computer, owner_github
from vidhi.core.guided_setup import State
from vidhi.core.run_record import vidhi_version
from vidhi.services.guided_setup import (
    Context,
    Status,
    StepView,
    app_slug_on,
    apply,
    refusal,
    run_command,
    status,
    stopped,
)
from vidhi.services.setup_files import git_toplevel, template_dir
from vidhi.services.sign_in import run_sign_in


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
    refused = refusal(context)
    if refused:
        out.write(refused.message + "\n")
        return refused.code
    if args.chat or args.apply:
        return _chat(args, context, out)
    return _Terminal(context, out, ask).run()


class _Terminal:
    """The run in the owner's terminal: it shows each step and passes the answers back."""

    def __init__(self, context: Context, out: TextIO, ask: Callable[[str], str]) -> None:
        """Hold the answers and what was already said."""
        self.context, self.out, self.ask = context, out, ask
        self.answers: dict[str, str] = {}
        self.done: list[str] = []
        self.left: list[str] = []
        self.last = ""

    def run(self) -> int:
        """Deal with one step after another until none is left or the owner stops."""
        try:
            now = status(self.context, self.answers)
            while True:
                self._say_done(now)
                if now.step is None:
                    self.out.write(f"\n{now.summary}\n")
                    return 0
                following = self._step(now.step)
                if following is None:
                    return self._stopped()
                if following.message:
                    self.out.write(following.message + "\n")
                # A step that changed before the yes is shown again and needs a new yes.
                if following.failed and not following.changed:
                    return 1
                now = following
        except (KeyboardInterrupt, EOFError) as stop:
            # A step stopped halfway says what it had already done.
            if str(stop):
                self.out.write(f"\n{stop}\n")
            return self._stopped()

    def _say_done(self, now: Status) -> None:
        """Name each step the first time it is seen to be done."""
        for title in now.done:
            if title not in self.done:
                self.done.append(title)
                self.out.write(f"Done: {title}.\n")
        for text in now.left:
            if text not in self.left:
                self.left.append(text)
                self.out.write(f"Left to do: {text}\n")

    def _step(self, step: StepView) -> Status | None:
        """Show one step and act on the owner's reply. None means the owner stops."""
        again = "Not done yet. " if self.last == step.id and step.state is State.OWNER else ""
        self.last = step.id
        self.out.write(f"\n{step.title}\n{again}{step.text}\n")
        if step.state is State.ASK:
            for question in step.questions:
                self.answers[question.key] = self._answer(question.label, question.default)
        elif step.state is State.CAN_DO:
            if not self._yes("Do this? [y/N]: "):
                return None
            return apply(self.context, step.id, step.code, self.answers)
        elif step.command and self._yes(f"Run `{' '.join(step.command)}` now? [y/N]: "):
            run_command(self.context, step.id, self.answers)
        elif self.ask("Press Enter when done, or type q to stop: ").strip().lower() == "q":
            return None
        return status(self.context, self.answers)

    def _yes(self, prompt: str) -> bool:
        """Whether the owner types yes."""
        return self.ask(prompt).strip().lower() in ("y", "yes")

    def _answer(self, label: str, default: str | None) -> str:
        """One answer, asked again while it is empty and nothing is suggested."""
        shown = f"{label} [{default}]: " if default is not None else f"{label}: "
        while True:
            answer = self.ask(shown).strip() or default
            if answer:
                return answer

    def _stopped(self) -> int:
        """Say what was done."""
        self.out.write(f"\n{stopped(tuple(self.done))}\n")
        return 0


def _chat(args: argparse.Namespace, context: Context, out: TextIO) -> int:
    """One turn: make the step named by --apply, or only read, and show the result as data."""
    answers = dict(item.split("=", 1) for item in args.answer if "=" in item)
    if args.apply:
        now = apply(context, args.apply, args.code or "", answers, agreed=args.yes)
    else:
        now = status(context, answers)
    json.dump(_as_data(now), out)
    out.write("\n")
    return 0


def _as_data(now: Status) -> dict[str, object]:
    """The result as data for Claude Code."""
    data: dict[str, object] = {
        "message": now.message,
        "done": list(now.done),
        "left": list(now.left),
        "step": None,
    }
    step = now.step
    if step is None:
        data["summary"] = now.summary
        return data
    data["step"] = {
        "id": step.id,
        "title": step.title,
        "state": step.state.value,
        "text": step.text,
        "command": " ".join(step.command),
        "questions": [
            {"key": q.key, "label": q.label, "default": q.default} for q in step.questions
        ],
        "code": step.code,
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


def main(argv: list[str] | None = None) -> None:
    """Console entry point `init`, run in the project folder."""
    cwd = Path.cwd()
    environ = environment()
    template, rules = template_dir(), generic_dir()
    if template is None or rules is None:
        sys.exit("This vidhi package has no project template or rules: reinstall it.")
    context = Context(
        root=git_toplevel(cwd) or cwd,
        gh=owner_github(),
        computer=owner_computer(),
        environ=environ,
        version=vidhi_version(),
        template_dir=template,
        rules_dir=rules,
        claude_problem=lambda: run_sign_in(environ).problem,
        app_slug=app_slug_on,
        images=_images,
    )
    sys.exit(
        run(sys.argv[1:] if argv is None else argv, context=context, out=sys.stdout, ask=input)
    )
