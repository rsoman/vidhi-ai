"""The checks behind harness-doctor: the project uses one vidhi version everywhere and its rules can
be found.
"""

import json
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any

from vidhi.adapters.github_cli import AppCheckError, Gh
from vidhi.config.env import environment
from vidhi.core.architecture_settings import unused_settings
from vidhi.core.outcome import Line, Outcome
from vidhi.core.project import SETTINGS_FILE, Project, ProjectConfigError, load_project
from vidhi.core.rules import (
    RulesError,
    missing_stack,
    no_rules_sentence,
    resolve_rule,
    resolve_rules,
)
from vidhi.core.version_places import HARNESS_REPOSITORY, USES
from vidhi.services.box_step import fixed_values
from vidhi.services.github_settings import OLD_CHECK, github_checks, required_on_github
from vidhi.services.images import (
    IMAGE_NOTE,
    age_warnings,
    another_image,
    missing_images,
    uses_harness_workflows,
)
from vidhi.services.label_settings import label_check
from vidhi.services.metrics_settings import metrics_checks
from vidhi.services.team_box import BoxError

# The plugin's marketplace name and its repository.
MARKETPLACE = "vidhi"
REPOSITORY = HARNESS_REPOSITORY
# Added to each problem about versions that disagree.
USE_MOVE = "Run harness-move instead of editing it by hand."
CLAUDE_SETTINGS = Path(".claude") / "settings.json"
WORKFLOWS = Path(".github") / "workflows"
# The project's pipeline caller. Besides the pipeline itself, it re-runs the test guard after an
# approver's allow comment, so a project needs it even with the pipeline switched off.
PIPELINE_CALLER = WORKFLOWS / "vidhi-pipeline.yml"
# The caller of the walkthrough check, which earlier versions added.
OLD_WALKTHROUGH = WORKFLOWS / "vidhi-walkthrough.yml"


def check_project(root: Path, *, generic_dir: Path | None, running_version: str) -> list[str]:
    """Every problem in the project, as sentences. An empty list means it passes."""
    settings = SETTINGS_FILE.as_posix()
    try:
        project = load_project(root)
    except ProjectConfigError as error:
        return [str(error)]
    version = project.vidhi_version
    if not version:
        return [f"{settings} has no vidhi_version: name the vidhi version this project uses."]
    problems: list[str] = []
    if running_version != version:
        problems.append(
            f"harness-doctor is vidhi {running_version}, but {settings} names {version}: run it "
            "from the project's version."
        )
    # The repository that holds the plugin has no pin to check: the code under run is the plugin,
    # and a pin to a released copy would make every Claude Code session here load that copy over
    # the code being changed.
    if project.repository != REPOSITORY:
        problems += _plugin_pin(root, version)
        problems += _pipeline_caller(root)
    problems += _workflow_refs(root, version)
    problems += _rule_problems(project, generic_dir)
    problems += _empty_lists(project)
    problems += missing_images(root, project)
    problems += _container_problems(root, project)
    return problems


def _container_problems(root: Path, project: Project) -> list[str]:
    """What would stop a step on GitHub from getting the container for the team's commands."""
    if not uses_harness_workflows(root):
        return []
    problems: list[str] = []
    runners = project.runners
    # A kind of test with no image at all is already named by the check of the images.
    if not project.test_image and all(runner.image for runner in runners):
        problems.append(
            f"{SETTINGS_FILE.as_posix()} names no default image: set [tests] image. The team's "
            "commands on GitHub run in it."
        )
    try:
        fixed_values(runners)
    except BoxError as error:
        problems.append(str(error))
    return problems


def _container_notes(root: Path) -> list[str]:
    """What the owner should know about the container, without failing the check."""
    try:
        project = load_project(root)
    except ProjectConfigError:
        return []
    if not uses_harness_workflows(root):
        return []
    notes = [IMAGE_NOTE] if another_image(project) else []
    if not project.allowed_sites:
        notes.append(
            f"Note: {SETTINGS_FILE.as_posix()} lists no websites under [network] allowed, so the "
            "team's commands on GitHub reach none. Run the setup command (harness-init) to add "
            "the package sites."
        )
    return notes


def _plugin_pin(root: Path, version: str) -> list[str]:
    """Check that the Claude Code settings pin the vidhi plugin to the project's version."""
    path = root / CLAUDE_SETTINGS
    missing = (
        f"{CLAUDE_SETTINGS.as_posix()} does not add the {MARKETPLACE} marketplace from "
        f"{REPOSITORY} with a ref: add it at v{version}."
    )
    try:
        data: Any = json.loads(path.read_text(encoding="utf-8"))
        source = data["extraKnownMarketplaces"][MARKETPLACE]["source"]
        repo, ref = source["repo"], source["ref"]
    except (OSError, ValueError, KeyError, TypeError):
        return [missing]
    if repo != REPOSITORY:
        return [missing]
    if ref != f"v{version}":
        return [
            f"{CLAUDE_SETTINGS.as_posix()} pins the vidhi plugin to {ref}, but "
            f"{SETTINGS_FILE.as_posix()} names {version}. {USE_MOVE}"
        ]
    return []


def _pipeline_caller(root: Path) -> list[str]:
    """A missing pipeline caller, named with what needs it: the allow comments re-run the test
    guard through it, even while the pipeline is switched off."""
    if (root / PIPELINE_CALLER).is_file():
        return []
    return [
        f"{PIPELINE_CALLER.as_posix()} is missing: copy it from vidhi's project-template. Without "
        "it, an approver's /allow-test-change or /allow-protected-change does not run the test "
        "guard again, even with the pipeline switched off."
    ]


def _workflow_refs(root: Path, version: str) -> list[str]:
    """The workflow files that call vidhi at another version."""
    problems: list[str] = []
    folder = root / WORKFLOWS
    files = sorted([*folder.glob("*.yml"), *folder.glob("*.yaml")]) if folder.is_dir() else []
    for path in files:
        refs = USES.findall(path.read_text(encoding="utf-8"))
        for ref in sorted(set(refs) - {f"v{version}"}):
            problems.append(
                f"{(WORKFLOWS / path.name).as_posix()} uses vidhi {ref}, but "
                f"{SETTINGS_FILE.as_posix()} names {version}. {USE_MOVE}"
            )
    return problems


def _rule_problems(project: Project, rules_dir: Path | None) -> list[str]:
    """Rule conflicts and missing rules for every role and the always-on rules."""
    if rules_dir is None:
        return ["Cannot find the generic rules: set CLAUDE_PLUGIN_ROOT or VIDHI_RULES_DIR."]
    problems: set[str] = set()
    for role in project.role_writes:
        try:
            resolve_rules(rules_dir, project.root, project.stack, role)
        except RulesError as error:
            problems.add(str(error))
    try:
        resolve_rule("always-on.md", rules_dir, project.root)
    except RulesError as error:
        problems.add(str(error))
    return sorted(problems)


def _rule_notes(root: Path, rules_dir: Path | None) -> list[str]:
    """Each technology of the project that has no rules, with how to give it some."""
    if rules_dir is None:
        return []
    try:
        project = load_project(root)
    except ProjectConfigError:
        return []
    return [
        f"{no_rules_sentence(name)} Check the spelling, or add .harness/rules/stack/{name}.md."
        for name in missing_stack(rules_dir, project.root, project.stack)
    ]


def _empty_lists(project: Project) -> list[str]:
    """Each kind of test with a list written empty, which would find or accept nothing."""
    return [
        f"The {runner.label} have an empty list of {what}. Name at least one, or remove the line."
        for runner in project.runners
        for what, items in (
            ("file names", runner.files),
            ("expected failure types", runner.expected_types),
            ("expected failure messages", runner.expected_messages),
        )
        if not items
    ]


def _unused_settings(root: Path) -> list[str]:
    """A note for each setting in the project's settings that the harness no longer reads."""
    try:
        data = tomllib.loads((root / SETTINGS_FILE).read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return []
    return [
        f"Note: [architecture-review] {key} is no longer used; you can delete it from "
        f"{SETTINGS_FILE.as_posix()}."
        for key in unused_settings(data.get("architecture-review"))
    ]


# Exempt from the argument limit: each is one thing the check may look at.
def diagnose(  # noqa: PLR0913
    root: Path,
    *,
    generic_dir: Path | None,
    running_version: str,
    github: Gh | None = None,
    app_slug: Callable[[], str] | None = None,
    key_problem: str = "",
) -> Outcome:
    """Turn the problems into printed lines and an exit code. With github, check the GitHub settings
    too.
    """
    outcome = Outcome()
    problems = check_project(root, generic_dir=generic_dir, running_version=running_version)
    for problem in problems:
        outcome.warn(problem)
    if key_problem:
        outcome.warn(key_problem)
    failed = bool(problems) or bool(key_problem)
    if not failed:
        project = load_project(root)
        outcome.say(
            f"vidhi {project.vidhi_version} everywhere: plugin pin, workflows and settings; rules "
            f"resolve for {len(project.role_writes)} roles."
        )
    for note in _unused_settings(root) + _container_notes(root) + _rule_notes(root, generic_dir):
        outcome.say(note)
    outcome.lines.extend(_age_warnings(root))
    required: frozenset[str] = frozenset()
    if github is not None:
        try:
            project = load_project(root)
        except ProjectConfigError:
            outcome.warn("not checked: GitHub: the project's settings cannot be read.")
            outcome.code = 1
            return outcome
        required = required_on_github(github, project.repository)
        checks = github_checks(github, project, app_slug=app_slug or _no_app_check)
        checks.append(label_check(github, project.repository))
        for check in checks + metrics_checks(github, project):
            if check.state in ("ok", "note"):
                outcome.say(check.line())
            else:
                outcome.warn(check.line())
            failed = failed or check.state not in ("ok", "note")
    for note in _old_walkthrough(root, required):
        outcome.say(note)
    outcome.code = 1 if failed else 0
    return outcome


def _age_warnings(root: Path) -> list[Line]:
    """The lines about old test images. GitHub shows a marked line on the pull request's checks."""
    try:
        project = load_project(root)
    except ProjectConfigError:
        return []
    mark = "::warning::" if environment().get("GITHUB_ACTIONS") == "true" else ""
    return [Line(mark + warning) for warning in age_warnings(project)]


def _old_walkthrough(root: Path, required: frozenset[str]) -> list[str]:
    """A note when the project still has the walkthrough check of an earlier version."""
    if not (root / OLD_WALKTHROUGH).is_file() and OLD_CHECK not in required:
        return []
    return [
        f"Note: the walkthrough check is not needed any more. First take `{OLD_CHECK}` out of "
        f"the required checks in your branch rules, then delete {OLD_WALKTHROUGH.as_posix()}."
    ]


def _no_app_check() -> str:
    """The App check when no way to sign in as the App was given."""
    raise AppCheckError("no agent App check available")
