"""harness-init: sets the harness up in a project, showing every change and never overwriting.

uvx --from git+https://github.com/rsoman/vidhi-ai@vX.Y.Z harness-init
"""

import argparse
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from vidhi.adapters.github_cli import Gh, GhCli
from vidhi.config.env import environment, generic_dir
from vidhi.core.project import SETTINGS_FILE, ProjectConfigError, load_project
from vidhi.core.run_record import vidhi_version
from vidhi.services.doctor import check_project
from vidhi.services.existing_code import has_existing_code
from vidhi.services.github_settings import (
    APP_ID_VARIABLE,
    CLAUDE_SECRETS,
    GUIDE_SECTION,
    REQUIRED_CHECKS,
    REQUIRED_SECRETS,
    REQUIRED_VARIABLES,
    SLUG,
    SLUG_VARIABLE,
    Change,
    GitHubUnreachable,
    apply,
    found_check_names,
    own_checks,
    planned_changes,
)
from vidhi.services.images import LookUp
from vidhi.services.label_settings import label_change
from vidhi.services.metrics_settings import ENVIRONMENT, SECRET, metrics_changes
from vidhi.services.setup_files import (
    REPOSITORY,
    Answers,
    FileChange,
    Found,
    SetupError,
    available_stacks,
    find_defaults,
    git_toplevel,
    plan_files,
    template_dir,
    write_files,
)
from vidhi.services.setup_images import ImageSetup, check_image_answers

# Said by the command as well as the guide, in the same words, so the owner reads it once.
# Said when the project already has code: the step that checks it against what is written.
ONBOARD_HINT = (
    "This project already has code. Before its first feature, run `harness-step onboard [area]` "
    "(one area at a time) to check what the code does against its specs and product pages. "
    "Setup does not run it."
)
ONE_VERSION = (
    "Note: every project on this computer must use the same harness version (vidhi {version}). "
    "Moving one project to another version means moving them all."
)
NONE = "none"
NO_SETTINGS = (
    f"Stopped: the GitHub settings need {SETTINGS_FILE.as_posix()}. "
    "Run setup again and say yes to the files."
)
UNREADABLE_SETTINGS = (
    f"Stopped: the GitHub settings need a readable {SETTINGS_FILE.as_posix()}. "
    "Fix it and run setup again."
)
LEFT_OUT = "Files: left out. Run setup again to get them."
# The workflow that reports the check the default branch rules require.
GUARD_WORKFLOW = ".github/workflows/vidhi-test-guard.yml"
NO_GUARD_WORKFLOW = (
    f"Note: there is no {GUARD_WORKFLOW} here. The branch rules require the check "
    f"{', '.join(REQUIRED_CHECKS)}: unless a workflow reports that check, do not require it, "
    "or it blocks every pull request."
)


class MissingAnswer(Exception):
    """An answer is needed but questions are off (--no-input); the message names its flag."""


@dataclass
class Asker:
    """Asks the owner, or with --no-input answers from the options and what was found."""

    ask: Callable[[str], str]
    out: TextIO
    no_input: bool

    def text(self, label: str, flag: str, given: str | None, default: str | None) -> str:
        """One answer: the flag's value; else, without questions, the default (said aloud) or
        MissingAnswer; else asked, again and again while it is empty and there is no default."""
        if given is not None:
            return given
        if self.no_input:
            if default is None:
                raise MissingAnswer(f"Missing answer: give {flag}.")
            # The label without its explanation in brackets, e.g. "Stack: python (found)".
            self.out.write(f"{label.split(' (')[0]}: {default} (found)\n")
            return default
        prompt = f"{label} [{default}]: " if default is not None else f"{label}: "
        while True:
            answer = self.ask(prompt).strip()
            if answer:
                return answer
            if default is not None:
                return default
            self.out.write(f"Type an answer{', or none' if label != 'Repository' else ''}.\n")

    def confirm(self, prompt: str, yes: bool) -> bool:
        """A yes or no: --yes says yes; without questions and without --yes it is missing."""
        if yes:
            return True
        if self.no_input:
            raise MissingAnswer("Missing answer: give --yes to confirm.")
        return self.ask(f"{prompt}? [y/N]: ").strip().lower() in ("y", "yes")


def _parser() -> argparse.ArgumentParser:
    """The command's flags: one per question, plus --yes and --no-input."""
    parser = argparse.ArgumentParser(
        prog="harness-init",
        description="Set the vidhi harness up in this project (spec 003). Every question can be "
        "answered with a flag; a list answer of 'none' means an empty list.",
    )
    parser.add_argument("--repository", help="owner/name on GitHub")
    parser.add_argument("--id", dest="project_id", help="short project id")
    parser.add_argument("--stack", help="stacks, comma-separated")
    parser.add_argument("--tests", help="test folders, comma-separated")
    parser.add_argument("--protected", help="protected areas, comma-separated")
    parser.add_argument("--approvers", help="approvers' GitHub logins, comma-separated")
    parser.add_argument("--checks", help="the project's own required checks, comma-separated")
    parser.add_argument("--agent-slug", help="the agent App's slug")
    parser.add_argument("--image", help="the container image for tests, or none")
    parser.add_argument(
        "--install",
        action="append",
        default=[],
        help="the install command of one kind of test, as prefix=command; repeat for each",
    )
    parser.add_argument("--github", choices=("now", "manual"), help="apply GitHub settings now")
    parser.add_argument("--yes", action="store_true", help="confirm the files and each change")
    parser.add_argument("--no-input", action="store_true", help="ask no questions")
    return parser


def _items(text: str) -> tuple[str, ...]:
    """A comma-separated answer as a tuple; "none" is the empty list."""
    if text.strip().lower() == NONE:
        return ()
    return tuple(piece.strip() for piece in text.split(",") if piece.strip())


def _folders(items: tuple[str, ...]) -> tuple[str, ...]:
    """Folder answers with forward slashes and one trailing slash, as the settings expect."""
    return tuple(item.replace("\\", "/").rstrip("/") + "/" for item in items)


def _joined(items: tuple[str, ...], empty: bool) -> str | None:
    """A found list as a default: None in a new, empty repository (no default), "none" when
    nothing was found in an existing one, else the items comma-separated."""
    if empty:
        return None
    return ", ".join(items) if items else NONE


# Exempt from the argument limit: every outside dependency of setup (folder, terminal, gh,
# environment, templates) is passed in so tests can run the whole conversation; all named.
def run(  # noqa: PLR0913
    argv: list[str],
    *,
    cwd: Path,
    out: TextIO,
    ask: Callable[[str], str],
    gh: Gh,
    environ: Mapping[str, str],
    template_dir: Path | None,
    rules_dir: Path | None,
    version: str,
    look_up: LookUp | None = None,
) -> int:
    """The whole setup. Saying no to the files still offers the GitHub settings, when the project
    has a settings file. Exit 0 done or declined, 1 a check failed or GitHub refused, 2 a missing
    answer.
    """
    try:
        args = _parser().parse_args(argv)
    except SystemExit as stop:
        return int(stop.code or 0)
    if environ.get("HARNESS_ROLE"):
        out.write("harness-init does not run inside a team run (HARNESS_ROLE is set).\n")
        return 2
    root = git_toplevel(cwd)
    if root is None:
        out.write(f"{cwd} is not inside a git repository: run git init (or clone it) first.\n")
        return 2
    if template_dir is None or rules_dir is None:
        out.write("This vidhi package has no project template or rules: reinstall it.\n")
        return 2
    asker = Asker(ask, out, args.no_input)
    try:
        answers, approvers = _gather(asker, args, root, rules_dir, gh)
        if args.no_input:
            _check_github_answers(args)
        check_image_answers(root, args.image, args.install)
        changes = plan_files(root, template_dir, answers, version)
    except MissingAnswer as missing:
        out.write(f"{missing} Nothing written.\n")
        return 2
    except SetupError as error:
        out.write(f"{error}\nNothing written.\n")
        return 2
    out.write("\n" + ONE_VERSION.format(version=version) + "\n\n")
    images = ImageSetup(asker, root, look_up, yes=args.yes)
    code = _files_step(
        asker,
        args,
        root,
        changes=changes,
        rules_dir=rules_dir,
        version=version,
        images=images,
    )
    if code is None and (stopped := _stop_without_files(out, root)) is not None:
        return stopped
    _name_onboarding(out, root)
    checks = _saved_checks(root)
    _check_notes(out, answers.checks, checks)
    try:
        github_code = _github_step(
            asker,
            args,
            gh,
            repository=answers.repository,
            root=root,
            approvers=approvers,
            checks=checks,
            version=version,
        )
    except MissingAnswer as missing:
        out.write(f"{missing}\n")
        return 2
    return _ending(out, code, github_code)


def _gather(
    asker: Asker, args: argparse.Namespace, root: Path, rules_dir: Path, gh: Gh
) -> tuple[Answers, tuple[str, ...]]:
    """Every answer for the files, plus the approvers (they go to GitHub, not to a file)."""
    found: Found = find_defaults(root)
    # Taken from the git remote when it is on GitHub, asked only when there is none.
    repository = args.repository or found.repository
    if repository and args.repository is None:
        asker.out.write(f"Repository: {repository} (from the git remote)\n")
    while not REPOSITORY.fullmatch(repository):
        repository = asker.text(
            "Repository on GitHub (owner/name)", "--repository", args.repository, None
        )
        if not REPOSITORY.fullmatch(repository):
            if args.repository is not None or asker.no_input:
                raise SetupError(f"'{repository}' is not owner/name.")
            asker.out.write(f"'{repository}' is not owner/name.\n")
    name = repository.split("/")[1].lower()
    project_id = asker.text("Project id", "--id", args.project_id, name)
    stacks = available_stacks(rules_dir, root)
    stack = _stack_answer(asker, args, found, stacks)
    tests = _folders(
        _items(asker.text("Test folders", "--tests", args.tests, _joined(found.tests, found.empty)))
    )
    protected = _folders(
        _items(
            asker.text(
                "Protected areas",
                "--protected",
                args.protected,
                _joined(found.protected, found.empty),
            )
        )
    )
    approvers = _items(
        asker.text(
            "Approvers (GitHub logins)",
            "--approvers",
            args.approvers,
            _joined(found.approvers, found.empty),
        )
    )
    # A new, empty repository has no checks to find.
    ran = () if found.empty else found_check_names(gh, repository)
    checks = _items(
        asker.text(
            "Required checks (the project's own, comma-separated)",
            "--checks",
            args.checks,
            _joined(ran, found.empty),
        )
    )
    answers = Answers(repository, project_id, stack, tests, protected, found.sources, checks)
    return answers, approvers


def _stack_answer(
    asker: Asker, args: argparse.Namespace, found: Found, stacks: tuple[str, ...]
) -> tuple[str, ...]:
    """The stack, refused and asked again while it names a stack with no rules."""
    label = f"Stack (comma-separated; available: {', '.join(stacks)})"
    given = args.stack
    while True:
        answer = _items(asker.text(label, "--stack", given, _joined(found.stack, found.empty)))
        unknown = [name for name in answer if name not in stacks]
        if not unknown:
            return answer
        message = f"No rules for stack '{unknown[0]}'. Available: {', '.join(stacks)}."
        if given is not None or asker.no_input:
            raise SetupError(message)
        asker.out.write(message + "\n")


def _check_github_answers(args: argparse.Namespace) -> None:
    """Without questions, the GitHub part's answers must be there before any file is written."""
    if args.github is None:
        raise MissingAnswer("Missing answer: give --github now or --github manual.")
    if not args.yes:
        raise MissingAnswer("Missing answer: give --yes to confirm.")
    if args.github == "now" and not args.agent_slug:
        raise MissingAnswer("Missing answer: give --agent-slug.")


def _ending(out: TextIO, files_code: int | None, github_code: int) -> int:
    """Say that the files were left out, if they were, and give the command's exit code."""
    if files_code is None:
        out.write(LEFT_OUT + "\n")
    return max(files_code or 0, github_code)


def _stop_without_files(out: TextIO, root: Path) -> int | None:
    """The exit code when the GitHub settings cannot follow a "no" to the files, else None. They
    need a readable settings file. Also warns when the required check has no workflow."""
    if not (root / SETTINGS_FILE).is_file():
        out.write(NO_SETTINGS + "\n")
        return 0
    try:
        load_project(root)
    except ProjectConfigError as error:
        out.write(f"{UNREADABLE_SETTINGS} {error}\n")
        return 1
    if not (root / GUARD_WORKFLOW).is_file():
        out.write("\n" + NO_GUARD_WORKFLOW + "\n")
    return None


# Exempt from the argument limit: the step needs the answers, the planned files and the
# version; all but the first three are named at every call.
def _files_step(  # noqa: PLR0913
    asker: Asker,
    args: argparse.Namespace,
    root: Path,
    *,
    changes: list[FileChange],
    rules_dir: Path,
    version: str,
    images: ImageSetup,
) -> int | None:
    """Show, confirm, write and check the files. None when the owner declined (nothing is
    written or checked), else 0 when the health check passed and 1 when it did not."""
    out = asker.out
    verbs = {"add": "add", "merge": "merge into", "keep": "keep"}
    out.write("Files:\n")
    for change in changes:
        note = f" ({change.note})" if change.note else ""
        if change.action == "keep" and change.note == "exists; left as it is":
            note = " (exists; left as it is)"
        out.write(f"  {verbs[change.action]:<10} {change.path}{note}\n")
    for change in changes:
        if change.action == "merge":
            out.write(f"\n{change.path} after the merge:\n{change.content}\n")
    if all(change.action == "keep" for change in changes):
        out.write("Nothing to add: every file is already there.\n")
    else:
        if not asker.confirm("Write these files", args.yes):
            out.write("Nothing written.\n")
            return None
        written = write_files(root, changes)
        out.write(f"Wrote {len(written)} files.\n")
    images.run(args.image, args.install)
    out.write("\nHealth check:\n")
    problems = check_project(root, generic_dir=rules_dir, running_version=version)
    for problem in problems:
        out.write(f"  {problem}\n")
    if not problems:
        out.write(f"  vidhi {version} everywhere: plugin pin, workflows and settings.\n")
    return 1 if problems else 0


# Exempt from the argument limit: the step needs gh, the answers and what the repository
# should be set to; all but the first three are named at every call.
def _github_step(  # noqa: PLR0913
    asker: Asker,
    args: argparse.Namespace,
    gh: Gh,
    *,
    repository: str,
    root: Path,
    approvers: tuple[str, ...],
    checks: tuple[str, ...],
    version: str,
) -> int:
    """Offer to change the GitHub settings, or print them to set by hand. 1 if any was refused."""
    out = asker.out
    # The guide at the command's own tag, so the steps match the version being set up.
    guide = f"https://github.com/rsoman/vidhi-ai/blob/v{version}/{GUIDE_SECTION}"
    out.write("\n")
    owner_variable = _owner_variable(root)
    if _github_choice(asker, args) == "manual":
        out.write(f"Nothing changed on GitHub. Follow the guide: {guide}\n")
        out.write(f"  {owner_variable} = {', '.join(approvers) or '<approvers>'}\n")
        out.write(f"  {SLUG_VARIABLE} = {args.agent_slug or '<your agent App slug>'}\n")
        required = (*REQUIRED_CHECKS, *own_checks(checks))
        out.write(f"  checks required on the default branch: {', '.join(required)}\n")
        _by_hand(out, guide)
        return 0
    slug = _agent_slug(asker, args)
    if slug is None:
        return 2
    try:
        changes = planned_changes(
            gh,
            repository,
            owner_variable=owner_variable,
            approvers=approvers,
            agent_slug=slug,
            project_checks=checks,
        )
    except GitHubUnreachable as error:
        out.write(f"Could not read {repository} on GitHub: {error}\n")
        out.write(f"Nothing changed on GitHub. Run again, or follow the guide: {guide}\n")
        return 1
    changes += [*metrics_changes(gh, repository), label_change(gh, repository)]
    made, skipped, refused = _apply_changes(asker, args, gh, changes)
    out.write(
        f"\nMade: {len(made)}{_names(made)}. Skipped: {len(skipped)}{_names(skipped)}. "
        f"Refused: {len(refused)}{_names(refused)}.\n"
    )
    if refused or skipped:
        out.write(f"Run harness-init again to finish, or follow the guide: {guide}\n")
    _by_hand(out, guide)
    return 1 if refused else 0


def _github_choice(asker: Asker, args: argparse.Namespace) -> str:
    """ "now" or "manual": the --github flag, else asked until one of the two is typed."""
    choice = args.github
    while choice not in ("now", "manual"):
        if asker.no_input:
            raise MissingAnswer("Missing answer: give --github now or --github manual.")
        choice = (
            asker.ask(
                "GitHub settings: apply them now with gh, or by hand from the guide? [now/manual]: "
            )
            .strip()
            .lower()
        )
    return choice


def _agent_slug(asker: Asker, args: argparse.Namespace) -> str | None:
    """A valid agent App slug: from --agent-slug or asked again until valid. None when the flag
    itself holds an invalid slug, since asking again would only repeat the same flag."""
    slug = args.agent_slug or ""
    while not SLUG.fullmatch(slug):
        slug = asker.text("Agent App slug", "--agent-slug", args.agent_slug, None)
        if not SLUG.fullmatch(slug):
            asker.out.write(f"'{slug}' is not a GitHub App slug (lower-case letters, digits, -).\n")
            if args.agent_slug is not None:
                return None
    return slug


def _apply_changes(
    asker: Asker, args: argparse.Namespace, gh: Gh, changes: list[Change]
) -> tuple[list[str], list[str], list[str]]:
    """Show each change and apply it if the owner agrees."""
    out = asker.out
    made: list[str] = []
    skipped: list[str] = []
    refused: list[str] = []
    for change in changes:
        if change.done:
            out.write(f"Already set: {change.name}: {change.today}\n")
            continue
        out.write(f"\n{change.name}\n  today: {change.today}\n  new: {change.new}\n")
        if not asker.confirm(f"Apply: {change.name}", args.yes):
            skipped.append(change.name)
            continue
        refusal = apply(gh, change)
        if refusal is None:
            made.append(change.name)
        else:
            refused.append(change.name)
            out.write(f"Refused: {change.name}: {refusal}\n")
    return made, skipped, refused


def _by_hand(out: TextIO, guide: str) -> None:
    """Name what the owner must add by hand, because the command never handles a secret."""
    out.write(
        f"Set by hand (the guide shows how): variable {APP_ID_VARIABLE}; secrets "
        f"{CLAUDE_SECRETS} (only one; a key is billed for what it uses), "
        f"{', '.join(REQUIRED_SECRETS)}; a deploy key with write access, its private half as "
        f"{SECRET} in the environment {ENVIRONMENT}. {guide}\n"
    )


def _name_onboarding(out: TextIO, root: Path) -> None:
    """Say which step describes the code, when the project already has some."""
    if has_existing_code(root):
        out.write(ONBOARD_HINT + "\n")


def _names(names: list[str]) -> str:
    """A list of change names in brackets, or nothing when empty."""
    return f" ({'; '.join(names)})" if names else ""


def _saved_checks(root: Path) -> tuple[str, ...]:
    """The project checks the settings file names, none when it cannot be read (the health check
    reports unreadable settings on its own)."""
    try:
        return load_project(root).required_checks
    except ProjectConfigError:
        return ()


def _check_notes(out: TextIO, answered: tuple[str, ...], saved: tuple[str, ...]) -> None:
    """Say what the owner still has to do about the project's checks: add them to a settings file
    that was kept as it was, or name one, since the health check fails without one."""
    if answered and answered != saved:
        out.write(
            f"\n{SETTINGS_FILE.as_posix()} was kept as it is. Add the checks to it: "
            f"required_checks = {list(answered)} under [project].\n"
        )
    if not own_checks(saved) and not answered:
        out.write(
            "\nNo check of the project's own is named, so the health check that looks at GitHub "
            "will fail until one is. Name one in required_checks under [project] in "
            f"{SETTINGS_FILE.as_posix()}.\n"
        )


def _owner_variable(root: Path) -> str:
    """The approvers' variable the project's settings name, HARNESS_OWNER when unreadable (the
    template's name; the health check reports unreadable settings on its own)."""
    try:
        return load_project(root).owner_variable
    except ProjectConfigError:
        return next(iter(REQUIRED_VARIABLES))


def main() -> None:
    """Console entry point `harness-init`, run in the project folder."""
    sys.exit(
        run(
            sys.argv[1:],
            cwd=Path.cwd(),
            out=sys.stdout,
            ask=input,
            gh=GhCli(),
            environ=environment(),
            template_dir=template_dir(),
            rules_dir=generic_dir(),
            version=vidhi_version(),
        )
    )
