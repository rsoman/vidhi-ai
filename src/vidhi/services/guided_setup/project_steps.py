"""The steps for the project: its repository, the harness's files and the setup pull request."""

from collections.abc import Iterator, Mapping
from typing import Any, cast

from vidhi.core.guided_setup import DONE, Found, Question, State, Step, StepFailed
from vidhi.core.package_sites import missing_sites
from vidhi.core.project import SETTINGS_FILE, ProjectConfigError, load_project
from vidhi.services.doctor import check_project
from vidhi.services.github_settings import found_check_names
from vidhi.services.guided_setup.context import APPROVERS, Context
from vidhi.services.images import missing_images
from vidhi.services.metrics_settings import CALLER, ENVIRONMENT, SECRET
from vidhi.services.setup_files import (
    Answers,
    FileChange,
    SetupError,
    available_stacks,
    find_defaults,
    plan_files,
    write_files,
)

SETTINGS = SETTINGS_FILE.as_posix()
REVIEW_CALLER = ".github/workflows/vidhi-review.yml"


class RepositoryStep:
    """A repository on GitHub."""

    id = "repository"
    title = "repository on GitHub"

    def __init__(self, context: Context) -> None:
        """Keep what the step reads."""
        self.context = context

    def look(self, answers: Mapping[str, str]) -> Found:
        """Done when the folder's remote is a repository GitHub knows."""
        repository = self.context.repository
        if repository and self.context.gh.api("GET", f"repos/{repository}").ok:
            return DONE
        return Found(
            State.OWNER,
            "This folder needs a repository on GitHub. Check that your code holds no keys, then:\n"
            "  git init\n  gh repo create <name> --private --source=.\n  git push -u origin HEAD",
        )

    def apply(self, answers: Mapping[str, str]) -> str:
        """The owner creates the repository."""
        return ""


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
            if not all(question.key in answers for question in questions):
                return Found(State.ASK, "Setup writes the harness's files.", questions)
        try:
            changes = self._changes(answers)
        except SetupError as error:
            return Found(State.OWNER, str(error))
        written = [change for change in changes if change.action != "keep"]
        if written:
            return Found(State.CAN_DO, self._shown(written, answers))
        problems = self._problems()
        return Found(State.OWNER, "\n".join(problems)) if problems else DONE

    def apply(self, answers: Mapping[str, str]) -> str:
        """Write the files, then the test images."""
        new = not (self.context.root / SETTINGS_FILE).is_file()
        try:
            written = write_files(self.context.root, self._changes(answers))
        except (SetupError, OSError) as error:
            raise StepFailed(str(error)) from error
        said = self.context.images(self.context.root, answers.get("image", "none")) if new else ""
        return f"Wrote {len(written)} files.\n{said}".rstrip()

    def _elsewhere(self) -> str:
        """Where the files already are on GitHub, when they are not in this folder."""
        repository, gh = self.context.repository, self.context.gh
        if gh.api("GET", f"repos/{repository}/contents/{SETTINGS}").ok:
            return "The harness's files are already on GitHub. Run `git pull`, then go on."
        number = open_setup_pull(self.context)
        if number:
            return (
                "The harness's files are in an open pull request. Run "
                f"`gh pr checkout {number[0]}`, then go on."
            )
        return ""

    def _questions(self) -> tuple[Question, ...]:
        """What only the owner knows, with what the folder suggests."""
        found = find_defaults(self.context.root)
        checks = found_check_names(self.context.gh, self.context.repository)

        def joined(items: tuple[str, ...]) -> str:
            return ", ".join(items) if items else "none"

        stacks = available_stacks(self.context.rules_dir, self.context.root)
        image = "node:24" if "typescript-react" in found.stack else "python:3.13"
        return (
            Question("stack", f"Stack (available: {', '.join(stacks)})", joined(found.stack)),
            Question("tests", "Test folders", joined(found.tests)),
            Question("protected", "Protected areas", joined(found.protected)),
            Question("checks", "Your project's own required checks", joined(checks)),
            Question("image", "Test image (an official image, or none)", image),
        )

    def _answers(self, given: Mapping[str, str]) -> Answers:
        """The answers as the file writer takes them."""
        project = self.context.project()
        repository = self.context.repository
        name = repository.split("/")[-1].lower()
        found = find_defaults(self.context.root)
        if project is not None:
            return Answers(repository, project.id, project.stack, (), (), found.sources)

        def items(key: str, folders: bool = False) -> tuple[str, ...]:
            text = given.get(key, "none")
            if text.strip().lower() == "none":
                return ()
            parts = tuple(part.strip() for part in text.split(",") if part.strip())
            return tuple(p.rstrip("/") + "/" for p in parts) if folders else parts

        stack = items("stack")
        known = available_stacks(self.context.rules_dir, self.context.root)
        for each in stack:
            if each not in known:
                raise SetupError(f"No rules for stack '{each}'. Available: {', '.join(known)}.")
        return Answers(
            repository,
            name,
            stack,
            items("tests", folders=True),
            items("protected", folders=True),
            found.sources,
            items("checks"),
        )

    def _changes(self, answers: Mapping[str, str]) -> list[FileChange]:
        """What would happen to each file."""
        return plan_files(
            self.context.root,
            self.context.template_dir,
            self._answers(answers),
            self.context.version,
        )

    def _shown(self, written: list[FileChange], answers: Mapping[str, str]) -> str:
        """The files, the merged text, the image and the package sites, before the yes."""
        lines = ["Write these files:"]
        lines += [f"  {change.action} {change.path}" for change in written]
        lines += [
            f"\n{c.path} after the merge:\n{c.content}" for c in written if c.action == "merge"
        ]
        if not (self.context.root / SETTINGS_FILE).is_file():
            chosen = self._answers(answers)
            lines.append(f"Test image: {answers.get('image', 'none')}")
            sites = missing_sites(chosen.stack, ())
            if sites:
                lines.append(f"Allow the team's commands to reach: {', '.join(sites)}")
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


def open_setup_pull(context: Context) -> tuple[int, str] | None:
    """The number and address of an open pull request that brings the settings file."""
    repository = context.repository
    listed = context.gh.api("GET", f"repos/{repository}/pulls?state=open&per_page=30")
    if not listed.ok:
        return None
    for pull in cast(list[dict[str, Any]], listed.data or []):
        number = int(pull["number"])
        files = context.gh.api("GET", f"repos/{repository}/pulls/{number}/files?per_page=100")
        names = [str(item.get("filename")) for item in cast(list[dict[str, Any]], files.data or [])]
        if SETTINGS in names:
            return number, str(pull.get("html_url", ""))
    return None


class _Left:
    """Something that cannot be finished yet, or that nothing can check."""

    def __init__(self, step_id: str, text: str) -> None:
        """Keep what is left to do."""
        self.id = self.title = step_id
        self.text = text

    def look(self, answers: Mapping[str, str]) -> Found:
        """Always listed, never holding setup up."""
        return Found(State.LEFT, self.text)

    def apply(self, answers: Mapping[str, str]) -> str:
        """Nothing to make."""
        return ""


class LeftSteps:
    """What setup lists at the end."""

    def __init__(self, context: Context) -> None:
        """Keep what the steps read."""
        self.context = context

    def steps(self) -> Iterator[Step]:
        """One entry for each thing still to do."""
        project = self.context.project()
        if project is None:
            return
        if not project.required_checks:
            yield _Left(
                "checks",
                f"Name your project's own test check in required_checks in {SETTINGS}.",
            )
        if missing_images(self.context.root, project):
            yield _Left("image", "Name a test image: run `harness-init` to add it.")
        if self._metrics_key_missing():
            yield _Left(
                "metrics-key",
                f"Add the weekly metrics key: {self.context.guide('the-weekly-metrics-run')}",
            )
        repo = self.context.gh.api("GET", f"repos/{self.context.repository}")
        public = repo.ok and not cast(dict[str, Any], repo.data).get("private", False)
        if public and (self.context.root / REVIEW_CALLER).is_file():
            yield _Left(
                "actions-policy",
                "A public repository needs an Actions policy for the automatic review. Setup "
                "cannot check it: "
                + self.context.guide("a-public-repository-allow-the-automatic-review"),
            )

    def _metrics_key_missing(self) -> bool:
        """Whether the metrics run is set up and its key is not there."""
        if not (self.context.root / CALLER).is_file():
            return False
        path = f"repos/{self.context.repository}/environments/{ENVIRONMENT}/secrets"
        result = self.context.gh.api("GET", path)
        data = cast(dict[str, Any], result.data) if result.ok else {}
        return SECRET not in [str(item["name"]) for item in data.get("secrets", [])]


class PullRequestStep:
    """The harness's files on the default branch."""

    id = "setup-pull-request"
    title = "setup pull request"

    def __init__(self, context: Context) -> None:
        """Keep what the step reads."""
        self.context = context

    def look(self, answers: Mapping[str, str]) -> Found:
        """Done when merged, listed while open, else how to open it."""
        repository = self.context.repository
        if self.context.gh.api("GET", f"repos/{repository}/contents/{SETTINGS}").ok:
            return DONE
        pull = open_setup_pull(self.context)
        if pull:
            return Found(State.LEFT, f"Review and merge the setup pull request: {pull[1]}")
        approver = self.context.saved().get(APPROVERS, "you")
        return Found(
            State.OWNER,
            f"Open the setup pull request, for {approver} to merge:\n"
            "  git switch -c vidhi-setup\n"
            "  git add .harness .claude/settings.json .github/workflows\n"
            '  git commit -m "Set up vidhi"\n'
            "  git push -u origin vidhi-setup\n"
            "  gh pr create --fill",
        )

    def apply(self, answers: Mapping[str, str]) -> str:
        """The owner opens the pull request."""
        return ""
