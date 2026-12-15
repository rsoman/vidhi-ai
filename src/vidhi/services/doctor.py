"""`harness-doctor`: checks that a project uses one vidhi version everywhere and that its rules
resolve (spec 001 AC2, AC3, AC4, AC7; ADR 0001 sections 4 and 7).

Why: a project names its vidhi version in three places, the plugin pin in .claude/settings.json,
every reusable workflow it calls, and vidhi_version in .harness/project.toml. If they drift, the
agents, the workflows and the CLI run different harness versions without anyone noticing. The
project's CI runs this check (test-guard.yml), so drift fails before merge and each place is named
with the version found there.

With --github (spec 003 AC19, AC20) it also checks the project's GitHub settings through the
owner's gh: variables, secrets by name, the default branch's ruleset, the required checks and the
agent App (vidhi.adapters.github_cli, ADR 0004).
"""

import argparse
import json
import os
import re
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any, TextIO

from vidhi.adapters.app_token import AppTokenError, installed_app_slug
from vidhi.adapters.github_cli import AppCheckError, Gh, GhCli, github_checks
from vidhi.core.project import SETTINGS_FILE, Project, ProjectConfigError, load_project
from vidhi.core.rules import RulesError, generic_dir, resolve_rule, resolve_rules
from vidhi.core.run_record import vidhi_version

# The plugin's marketplace name and its repository (ADR 0001 section 7).
MARKETPLACE = "vidhi"
REPOSITORY = "rsoman/vidhi-ai"
CLAUDE_SETTINGS = Path(".claude") / "settings.json"
WORKFLOWS = Path(".github") / "workflows"
# `uses: rsoman/vidhi-ai/<path>@<ref>` in a workflow file; group 1 is the ref.
USES = re.compile(rf"uses:\s*{re.escape(REPOSITORY)}/\S+@(\S+)")


def check_project(root: Path, *, generic_dir: Path | None, running_version: str) -> list[str]:
    """Every problem found in the project at root, as sentences; an empty list means it passes.

    How:
    1. load the settings; if they are invalid, report that alone, since nothing else can be
       checked against them (AC4);
    2. vidhi_version must be set; without it the other places have nothing to agree with;
    3. this doctor must be that version, or it might judge by another version's rules;
    4. the plugin pin and every vidhi workflow must name v<vidhi_version> (AC3);
    5. every role's rules, and the always-on rules, must resolve (AC7: replaced and extended at
       once is named).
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
    problems += _plugin_pin(root, version)
    problems += _workflow_refs(root, version)
    problems += _rule_problems(project, generic_dir)
    return problems


def _plugin_pin(root: Path, version: str) -> list[str]:
    """The plugin pin in .claude/settings.json: the vidhi marketplace from this repository at
    ref v<version>. A missing or unreadable pin is a problem too, since the plugin then follows
    whatever the marketplace serves (AC2)."""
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
            f"{SETTINGS_FILE.as_posix()} names {version}."
        ]
    return []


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
                f"{SETTINGS_FILE.as_posix()} names {version}."
            )
    return problems


def _rule_problems(project: Project, rules_dir: Path | None) -> list[str]:
    """Rule conflicts and missing rules for every role and the always-on rules (AC7)."""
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


def run_cli(
    root: Path,
    out: TextIO,
    err: TextIO,
    *,
    generic_dir: Path | None,
    running_version: str,
    github: Gh | None = None,
    app_slug: Callable[[], str] | None = None,
) -> int:
    """Print each problem to err and exit 1, or a one-line summary to out and exit 0.

    With github (a Gh), the GitHub checks follow, even when the files have problems, so one run
    shows everything: ok lines to out, every other state to err, and any state but ok makes the
    exit code 1 (AC20: a check that could not run never passes).
    """
    problems = check_project(root, generic_dir=generic_dir, running_version=running_version)
    for problem in problems:
        err.write(f"{problem}\n")
    failed = bool(problems)
    if not problems:
        project = load_project(root)
        out.write(
            f"vidhi {project.vidhi_version} everywhere: plugin pin, workflows and settings; rules "
            f"resolve for {len(project.role_writes)} roles.\n"
        )
    if github is not None:
        try:
            project = load_project(root)
        except ProjectConfigError:
            err.write("not checked: GitHub: the project's settings cannot be read.\n")
            return 1
        for check in github_checks(github, project, app_slug=app_slug or _no_app_check):
            (out if check.state == "ok" else err).write(check.line() + "\n")
            failed = failed or check.state != "ok"
    return 1 if failed else 0


def _no_app_check() -> str:
    """The App check when no way to sign in as the App was given."""
    raise AppCheckError("no agent App check available")


def local_app_slug(repository: str) -> Callable[[], str]:
    """The agent App check on the owner's machine: sign in as the App with the local key
    (VIDHI_AGENT_KEY_FILE, VIDHI_AGENT_APP_ID) and ask GitHub for its installation on the
    repository (ADR 0004). Any failure, including no key set, makes the check "not checked"."""

    def check() -> str:
        """The slug of the App installed on the repository, or AppCheckError."""
        try:
            slug = installed_app_slug(os.environ, repository)
        except AppTokenError as error:
            raise AppCheckError(str(error)) from None
        if slug is None:
            raise AppCheckError("VIDHI_AGENT_KEY_FILE and VIDHI_AGENT_APP_ID are not set")
        return slug

    return check


def main() -> None:
    """Console entry point `harness-doctor [--github]`, run in the project's root (its CI or by
    hand). --github needs the owner's gh, signed in, and is meant for the owner's machine."""
    parser = argparse.ArgumentParser(prog="harness-doctor")
    parser.add_argument("--github", action="store_true", help="also check the GitHub settings")
    args = parser.parse_args()
    root = Path.cwd()
    github: Gh | None = GhCli() if args.github else None
    app: Callable[[], str] | None = None
    if args.github:
        try:
            app = local_app_slug(load_project(root).repository)
        except ProjectConfigError:
            app = None
    sys.exit(
        run_cli(
            root,
            sys.stdout,
            sys.stderr,
            generic_dir=generic_dir(),
            running_version=vidhi_version(),
            github=github,
            app_slug=app,
        )
    )
