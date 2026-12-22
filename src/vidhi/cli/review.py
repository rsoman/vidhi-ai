"""`harness-review decide|settings|fork-note|run [--pr N]`: the independent review on GitHub.

A project's caller file (project-template/.github/workflows/vidhi-review.yml) runs vidhi's
reusable review.yml on pull request events. That workflow calls this command four times:

    harness-review decide --pr N      whether this event starts a review, a fork note, or nothing
    harness-review settings           every secret and setting the review needs, by name
    harness-review fork-note --pr N   the one note a fork's PR gets instead of a review
    harness-review run --pr N         the review itself, through harness-step's run_step

This module reads the workflow's environment and arguments and prints the results; the rules
themselves are in vidhi.services.review.
"""

import argparse
import json
import subprocess
from pathlib import Path
from typing import Any, cast

from vidhi.adapters.github_rest import GitHubClient
from vidhi.cli.output import fail, finish
from vidhi.config.env import (
    approvers,
    environment,
    generic_dir,
    set_default,
    trusted_accounts,
)
from vidhi.core.context import PrContext
from vidhi.core.github import GitHubError
from vidhi.core.outcome import Outcome
from vidhi.core.project import ProjectConfigError, load_project
from vidhi.core.run_record import vidhi_version
from vidhi.services.doctor import check_project
from vidhi.services.review import (
    AUTO_VARIABLE,
    DEFAULT_MINUTES,
    GUIDE,
    TimedClaude,
    decide,
    github_refused,
    missing_settings,
    place_from_env,
    post_fork_note,
    review_on_github,
    use_default_branch_settings,
)
from vidhi.services.run_step import ClaudeRun


def _client(token_names: tuple[str, ...]) -> GitHubClient:
    """A GitHub client for GITHUB_REPOSITORY with the first token set among token_names; exits 2
    naming them when none is."""
    env = environment()
    token = next((env[name] for name in token_names if env.get(name)), "")
    repository = env.get("GITHUB_REPOSITORY", "")
    if not token or not repository:
        fail(f"Set GITHUB_REPOSITORY and one of {', '.join(token_names)}.", 2)
    return GitHubClient(token=token, repository=repository)


def _write_output(name: str, value: str) -> None:
    """Hand a value to later jobs through the file Actions names in GITHUB_OUTPUT (if any)."""
    path = environment().get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as file:
            file.write(f"{name}={value}\n")


def _cmd_decide(pr: int) -> Outcome:
    """`decide`: read the event, decide, and hand the action to the workflow as `action`."""
    env = environment()
    with open(env["GITHUB_EVENT_PATH"], encoding="utf-8") as file:
        event = cast(dict[str, Any], json.load(file))
    github = _client(("GITHUB_TOKEN",))
    decision = decide(
        env.get("GITHUB_EVENT_NAME", ""),
        event,
        github.pull_request(pr),
        repository=github.repository,
        auto_review=env.get(AUTO_VARIABLE, ""),
        files=github.changed_files(pr),
    )
    _write_output("action", decision.action)
    outcome = Outcome(code=1 if decision.owner_fix else 0)
    outcome.say(decision.reason)
    return outcome


def _cmd_settings() -> Outcome:
    """`settings`: name each missing secret or setting and fail, or say all are there."""
    missing = missing_settings(environment())
    outcome = Outcome()
    if missing:
        outcome.warn(f"The review cannot start. Missing: {', '.join(missing)}. See {GUIDE}.")
        outcome.code = 1
    else:
        outcome.say("Every secret and setting the review needs is set.")
    return outcome


def _cmd_fork_note(pr: int) -> Outcome:
    """`fork-note`: post the fork note once, as the agent App."""
    github = _client(("GH_TOKEN", "VIDHI_AGENT_TOKEN"))
    trusted = frozenset({f"{environment().get('VIDHI_AGENT_SLUG', '')}[bot]"})
    posted = post_fork_note(github, pr, trusted=trusted)
    outcome = Outcome()
    outcome.say("Fork note posted." if posted else "Fork note already on the PR.")
    return outcome


def _cmd_run(pr: int) -> Outcome:
    """`run`: the review itself, in the project's checkout, as the agent App.

    How: first put the default branch's settings folders in place of the PR's
    (use_default_branch_settings, from origin/<VIDHI_DEFAULT_BRANCH>); then load the project and
    the harness-doctor findings for it, then review_on_github with the plugin folder, the place
    and the time limit the workflow set. The workflow hands the
    approvers over as HARNESS_OWNER; a project whose settings name another variable gets them
    under that name too, so approvers() finds them.
    """
    rules_dir = generic_dir()
    root = Path.cwd()
    env = environment()
    branch = env.get("VIDHI_DEFAULT_BRANCH", "")
    if not branch:
        fail("The review did not start: VIDHI_DEFAULT_BRANCH is not set.", 1)
    try:
        use_default_branch_settings(root, f"origin/{branch}")
    except subprocess.CalledProcessError as error:
        fail(f"The review did not start: git failed: {error}", 1)
    problems = check_project(root, generic_dir=rules_dir, running_version=vidhi_version())
    try:
        project = load_project(root)
        set_default(project.owner_variable, env.get("HARNESS_OWNER", ""))
        slug = env.get("VIDHI_AGENT_SLUG", "")
        minutes = float(env.get("VIDHI_STEP_TIMEOUT_MIN") or DEFAULT_MINUTES)
        plugin = env.get("VIDHI_PLUGIN_DIR", "")
        github = _client(("GH_TOKEN", "VIDHI_AGENT_TOKEN"))
        return review_on_github(
            pr,
            PrContext(project, github, approvers(project), trusted_accounts(project)),
            ClaudeRun(
                TimedClaude(minutes * 60),
                generic_dir=rules_dir,
                repo=root,
                plugin_dir=Path(plugin) if plugin else None,
                place=place_from_env(env),
            ),
            agent_login=f"{slug}[bot]",
            problems=problems,
        )
    except (ProjectConfigError, ValueError) as error:
        fail(f"The review did not start: {error}", 1)


def main() -> None:
    """Console entry point `harness-review decide|settings|fork-note|run [--pr N]`, run by the
    reusable review workflow. Exit 0 ok, 1 refused or failed, 2 usage."""
    parser = argparse.ArgumentParser(prog="harness-review")
    parser.add_argument("command", choices=["decide", "settings", "fork-note", "run"])
    parser.add_argument("--pr", type=int)
    args = parser.parse_args()
    if args.command == "settings":
        finish(_cmd_settings())
    if args.pr is None:
        parser.error(f"{args.command} needs --pr")
    commands = {"decide": _cmd_decide, "fork-note": _cmd_fork_note, "run": _cmd_run}
    try:
        outcome = commands[args.command](args.pr)
    except GitHubError as error:
        outcome = github_refused(error)
    finish(outcome)
