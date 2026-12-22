"""The checks behind `harness-doctor` (the command is vidhi.cli.doctor): a project uses one vidhi
version everywhere and its rules resolve.

Why: a project names its vidhi version in three places, the plugin pin in .claude/settings.json,
every reusable workflow it calls, and vidhi_version in .harness/project.toml. If they drift, the
agents, the workflows and the CLI run different harness versions without anyone noticing. The
project's CI runs this check (test-guard.yml), so drift fails before merge and each place is named
with the version found there.

With --github it also checks the project's GitHub settings through the owner's gh: variables,
secrets by name, the default branch's ruleset, the required checks and the agent App
(vidhi.services.github_settings).
"""

import json
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any

from vidhi.adapters.github_cli import AppCheckError, Gh
from vidhi.core.architecture_settings import unused_settings
from vidhi.core.outcome import Outcome
from vidhi.core.project import SETTINGS_FILE, Project, ProjectConfigError, load_project
from vidhi.core.rules import RulesError, resolve_rule, resolve_rules
from vidhi.core.version_places import HARNESS_REPOSITORY, USES
from vidhi.services.github_settings import github_checks
from vidhi.services.metrics_settings import metrics_checks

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


def check_project(root: Path, *, generic_dir: Path | None, running_version: str) -> list[str]:
    """Every problem found in the project at root, as sentences; an empty list means it passes.

    How:
    1. load the settings; if they are invalid, report that alone, since nothing else can be checked
       against them;
    2. vidhi_version must be set; without it the other places have nothing to agree with;
    3. this doctor must be that version, or it might judge by another version's rules;
    4. the plugin pin (not asked of vidhi-ai itself) and every vidhi workflow must name
       v<vidhi_version>, and the pipeline caller must be there (not asked of vidhi-ai either);
    5. every role's rules, and the always-on rules, must resolve (replaced and extended at once is
       named).
    All problems are listed together, so one run shows everything to fix.
    """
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
    return problems


def _plugin_pin(root: Path, version: str) -> list[str]:
    """The plugin pin in .claude/settings.json: the vidhi marketplace from this repository at ref
    v<version>. A missing or unreadable pin is a problem too, since the plugin then follows
    whatever the marketplace serves."""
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
    """Each workflow file that calls a vidhi workflow at another ref than v<version>, with the
    ref it names. Files are read as text, line by line, because there is no YAML library (new
    tech) and the `uses:` line is all that matters."""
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


def diagnose(
    root: Path,
    *,
    generic_dir: Path | None,
    running_version: str,
    github: Gh | None = None,
    app_slug: Callable[[], str] | None = None,
) -> Outcome:
    """Each problem as an error line and code 1, or a one-line summary and code 0.

    With github (a Gh), the GitHub checks follow, even when the files have problems, so one run
    shows everything: ok lines as normal lines, every other state as error lines, and any state
    but ok makes the code 1 (a check that could not run never passes).
    """
    outcome = Outcome()
    problems = check_project(root, generic_dir=generic_dir, running_version=running_version)
    for problem in problems:
        outcome.warn(problem)
    failed = bool(problems)
    if not problems:
        project = load_project(root)
        outcome.say(
            f"vidhi {project.vidhi_version} everywhere: plugin pin, workflows and settings; rules "
            f"resolve for {len(project.role_writes)} roles."
        )
    for note in _unused_settings(root):
        outcome.say(note)
    if github is not None:
        try:
            project = load_project(root)
        except ProjectConfigError:
            outcome.warn("not checked: GitHub: the project's settings cannot be read.")
            outcome.code = 1
            return outcome
        checks = github_checks(github, project, app_slug=app_slug or _no_app_check)
        for check in checks + metrics_checks(github, project):
            if check.state == "ok":
                outcome.say(check.line())
            else:
                outcome.warn(check.line())
            failed = failed or check.state != "ok"
    outcome.code = 1 if failed else 0
    return outcome


def _no_app_check() -> str:
    """The App check when no way to sign in as the App was given."""
    raise AppCheckError("no agent App check available")
