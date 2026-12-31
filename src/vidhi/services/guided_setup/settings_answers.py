"""The questions that fill the project's settings, and the answers as the file writer takes
them."""

from collections.abc import Mapping
from pathlib import Path

from vidhi.core.guided_setup import Question
from vidhi.services.github_settings import found_check_names
from vidhi.services.guided_setup.context import Context
from vidhi.services.setup_files import Answers, SetupError, available_stacks, find_defaults


def questions(context: Context) -> tuple[Question, ...]:
    """What only the owner knows, with what the folder suggests."""
    found = find_defaults(context.root)
    checks = found_check_names(context.gh, context.repository)
    # A name with a quote in it could not be passed back safely.
    checks = tuple(name for name in checks if "'" not in name)
    stacks = available_stacks(context.rules_dir, context.root)
    return (
        Question("stack", f"Stack (available: {', '.join(stacks)})", _joined(found.stack)),
        Question("tests", "Test folders", _joined(found.tests)),
        Question("protected", "Protected areas", _joined(found.protected)),
        Question("checks", "Your project's own required checks", _joined(checks)),
    )


def wrong_stack(context: Context, given: Mapping[str, str]) -> str:
    """Why the stack answer cannot be used, or ""."""
    known = available_stacks(context.rules_dir, context.root)
    for each in _items(given.get("stack", "none")):
        if each not in known:
            return f"No rules for stack '{each}'. Available: {', '.join(known)}."
    return ""


def answers_for(context: Context, root: Path, repository: str, given: Mapping[str, str]) -> Answers:
    """The answers for the files of the project at root."""

    def folders(key: str) -> tuple[str, ...]:
        """The folders of an answer, each ending in a slash."""
        return tuple(each.rstrip("/") + "/" for each in _items(given.get(key, "none")))

    wrong = wrong_stack(context, given)
    if wrong:
        raise SetupError(wrong)
    return Answers(
        repository,
        repository.split("/")[-1].lower(),
        _items(given.get("stack", "none")),
        folders("tests"),
        folders("protected"),
        find_defaults(root).sources,
        _items(given.get("checks", "none")),
    )


def _items(text: str) -> tuple[str, ...]:
    """The parts of a comma-separated answer; "none" means nothing."""
    if text.strip().lower() == "none":
        return ()
    return tuple(part.strip() for part in text.split(",") if part.strip())


def _joined(items: tuple[str, ...]) -> str:
    """A suggestion as it is shown."""
    return ", ".join(items) if items else "none"
