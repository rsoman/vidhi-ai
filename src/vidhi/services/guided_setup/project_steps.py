"""The step for the harness's files in the project."""

from collections.abc import Mapping

from vidhi.adapters.github_cli import reason
from vidhi.core.guided_setup import DONE, Found, Question, State, StepFailed
from vidhi.core.project import SETTINGS_FILE, ProjectConfigError, load_project
from vidhi.services.doctor import check_project
from vidhi.services.github_settings import found_check_names
from vidhi.services.guided_setup.context import NOT_FOUND, SETTINGS, Context
from vidhi.services.guided_setup.pull_request import open_setup_pull
from vidhi.services.images import missing_images
from vidhi.services.setup_files import (
    Answers,
    FileChange,
    SetupError,
    available_stacks,
    find_defaults,
    plan_files,
    write_files,
)


class FilesStep:
    """The harness's files in the project."""

    id = "files"
    title = "project files"

    def __init__(self, context: Context) -> None:
        """Keep what the step reads."""
        self.context = context

    def look(self, answers: Mapping[str, str]) -> Found:
        """Done when every file is there and passes the health check."""
        if not (self.context.root / SETTINGS_FILE).is_file():
            elsewhere = self._elsewhere()
            if elsewhere:
                return Found(State.OWNER, elsewhere)
            questions = self._questions()
            wrong = self._wrong_stack(answers)
            if wrong or not all(question.key in answers for question in questions):
                text = f"Setup writes the harness's files.\n{wrong}".rstrip()
                return Found(State.ASK, text, questions)
        try:
            changes = self._changes(answers)
        except SetupError as error:
            return Found(State.OWNER, str(error))
        written = [change for change in changes if change.action != "keep"]
        if written:
            return Found(State.CAN_DO, self._shown(written))
        problems = self._problems()
        return Found(State.OWNER, "\n".join(problems)) if problems else DONE

    def apply(self, answers: Mapping[str, str]) -> str:
        """Write the files."""
        try:
            written = write_files(self.context.root, self._changes(answers))
        except (SetupError, OSError) as error:
            raise StepFailed(str(error)) from error
        return f"Wrote {len(written)} files."

    def _elsewhere(self) -> str:
        """Where the files already are on GitHub, when they are not in this folder."""
        repository, gh = self.context.repository, self.context.gh
        result = gh.api("GET", f"repos/{repository}/contents/{SETTINGS}")
        if result.ok:
            return "The harness's files are already on GitHub. Run `git pull`, then go on."
        if result.status != NOT_FOUND:
            return f"Could not look for the harness's files on GitHub: {reason(result)}"
        try:
            pull = open_setup_pull(self.context)
        except SetupError as error:
            return str(error)
        if pull:
            return (
                "The harness's files are in an open pull request. Run "
                f"`gh pr checkout {pull[0]}`, then go on."
            )
        return ""

    def _wrong_stack(self, answers: Mapping[str, str]) -> str:
        """Why the stack answer cannot be used, or ""."""
        known = available_stacks(self.context.rules_dir, self.context.root)
        for each in _items(answers.get("stack", "none")):
            if each not in known:
                return f"No rules for stack '{each}'. Available: {', '.join(known)}."
        return ""

    def _questions(self) -> tuple[Question, ...]:
        """What only the owner knows, with what the folder suggests."""
        found = find_defaults(self.context.root)
        checks = found_check_names(self.context.gh, self.context.repository)

        # A name with a quote in it could not be passed back safely.
        checks = tuple(name for name in checks if "'" not in name)
        stacks = available_stacks(self.context.rules_dir, self.context.root)
        return (
            Question("stack", f"Stack (available: {', '.join(stacks)})", _joined(found.stack)),
            Question("tests", "Test folders", _joined(found.tests)),
            Question("protected", "Protected areas", _joined(found.protected)),
            Question("checks", "Your project's own required checks", _joined(checks)),
        )

    def _answers(self, given: Mapping[str, str]) -> Answers:
        """The answers as the file writer takes them."""
        project = self.context.project()
        repository = self.context.repository
        name = repository.split("/")[-1].lower()
        found = find_defaults(self.context.root)
        if project is not None:
            return Answers(repository, project.id, project.stack, (), (), found.sources)

        def folders(key: str) -> tuple[str, ...]:
            """The folders of an answer, each ending in a slash."""
            return tuple(each.rstrip("/") + "/" for each in _items(given.get(key, "none")))

        wrong = self._wrong_stack(given)
        if wrong:
            raise SetupError(wrong)
        return Answers(
            repository,
            name,
            _items(given.get("stack", "none")),
            folders("tests"),
            folders("protected"),
            found.sources,
            _items(given.get("checks", "none")),
        )

    def _changes(self, answers: Mapping[str, str]) -> list[FileChange]:
        """What would happen to each file."""
        return plan_files(
            self.context.root,
            self.context.template_dir,
            self._answers(answers),
            self.context.version,
        )

    def _shown(self, written: list[FileChange]) -> str:
        """The files, with the text of the settings and of each merged file, before the yes."""
        lines = ["Write these files:"]
        lines += [f"  {change.action} {change.path}" for change in written]
        for change in written:
            if change.action == "merge" or change.path == SETTINGS:
                lines.append(f"\n{change.path}:\n{change.content}")
        return "\n".join(lines)

    def _problems(self) -> list[str]:
        """What the health check says, leaving out a test image that is still to be named."""
        root = self.context.root
        problems = check_project(
            root, generic_dir=self.context.rules_dir, running_version=self.context.version
        )
        try:
            images = missing_images(root, load_project(root))
        except ProjectConfigError:
            return problems
        return [p for p in problems if p not in images and "no default image" not in p]


def _items(text: str) -> tuple[str, ...]:
    """The parts of a comma-separated answer; "none" means nothing."""
    if text.strip().lower() == "none":
        return ()
    return tuple(part.strip() for part in text.split(",") if part.strip())


def _joined(items: tuple[str, ...]) -> str:
    """A suggestion as it is shown."""
    return ", ".join(items) if items else "none"
