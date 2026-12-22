"""harness-architecture-review: the architecture review, run by architecture.yml on GitHub.

settings       name each missing variable or secret
start          run the review, started by an approver
draft N        post the report, read from standard input, on report issue N
files          list the source files the review must read
unfinished N   mark report issue N as not finished
raise          turn the findings named by /raise into issues
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any, cast

from vidhi.adapters.git import tracked_files
from vidhi.adapters.github_architecture import ArchitectureClient
from vidhi.cli.claude_run import claude_run_from_environment
from vidhi.cli.output import fail, finish
from vidhi.config.env import (
    approvers,
    environment,
    generic_dir,
    set_default,
    take_workflow_approvers,
    trusted_accounts,
)
from vidhi.config.wiring import MissingTokenError, client_for, with_agent_token
from vidhi.core.architecture_review import source_files
from vidhi.core.constants import AGENT_SLUG_VARIABLE, AGENT_TOKEN_VARIABLE
from vidhi.core.context import PrContext
from vidhi.core.github import ArchitectureGitHub, Comment, GitHubError
from vidhi.core.outcome import Outcome
from vidhi.core.project import Project, ProjectConfigError, load_project
from vidhi.core.run_record import vidhi_version
from vidhi.services.architecture_raise import raise_findings
from vidhi.services.architecture_review import (
    fail_unfinished,
    post_draft,
    start_review,
    wrong_branch,
)
from vidhi.services.architecture_settings import missing_settings
from vidhi.services.doctor import check_project

GUIDE = "docs/setup-guide.md (step 6, GitHub settings this version needs)"


def _agent_identity(project: Project) -> None:
    """On the owner's computer, sign in as the agent App, because only the App's reports are
    trusted.
    """
    env = environment()
    if env.get("GH_TOKEN") or env.get("VIDHI_AGENT_TOKEN"):
        return
    minted = with_agent_token(dict(env), project)
    for name in (AGENT_TOKEN_VARIABLE, AGENT_SLUG_VARIABLE):
        if minted.get(name):
            set_default(name, minted[name])


def _context() -> PrContext[ArchitectureGitHub]:
    """The project, its GitHub client as the agent App, and who counts."""
    env = environment()
    project = load_project(Path.cwd())
    _agent_identity(project)
    env = environment()
    token = env.get("GH_TOKEN") or env.get("VIDHI_AGENT_TOKEN", "")
    if not token:
        fail("Set GH_TOKEN, or VIDHI_AGENT_KEY_FILE and VIDHI_AGENT_APP_ID for a local run.", 2)
    # Inside the agent's run only the token and the slug are passed on, so the repository comes from
    # the project's settings when the variable is missing.
    repository = env.get("GITHUB_REPOSITORY") or project.repository
    take_workflow_approvers(project)
    client = ArchitectureClient(token=token, repository=repository)
    return PrContext(project, client, approvers(project), trusted_accounts(project))


def _write_output(name: str, value: str) -> None:
    """Hand a value to later jobs through the file Actions names in GITHUB_OUTPUT (if any)."""
    path = environment().get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as file:
            file.write(f"{name}={value}\n")


def _owner_login() -> str:
    """The login of the person at the keyboard, from their own GitHub sign-in (the one thing a
    team run cannot fake), or "" when it cannot be read."""
    try:
        return client_for(load_project(Path.cwd())).viewer_login()
    except (MissingTokenError, GitHubError):
        return ""


def _cmd_start(_args: argparse.Namespace) -> Outcome:
    """`start`: the review, refused before anything is created unless it runs on the default branch
    and the project's harness versions agree."""
    env, root = environment(), Path.cwd()
    # The default-branch rule is for workflow runs, which can start from any branch; a run on the
    # owner's computer reviews the checkout they chose.
    wrong = wrong_branch(env.get("GITHUB_REF_NAME", ""), env.get("VIDHI_DEFAULT_BRANCH", ""))
    if wrong and env.get("GITHUB_ACTIONS") == "true":
        fail(wrong, 1)
    problems = check_project(root, generic_dir=generic_dir(), running_version=vidhi_version())
    if problems:
        fail("The review did not start: " + " ".join(problems), 1)
    actor = env.get("GITHUB_TRIGGERING_ACTOR") or env.get("GITHUB_ACTOR", "")
    if env.get("GITHUB_ACTIONS") != "true":
        actor = _owner_login()
    return start_review(
        _context(),
        claude_run_from_environment(root),
        actor=actor,
        repo=root,
        on_created=lambda number: _write_output("issue", str(number)),
    )


def _cmd_settings(_args: argparse.Namespace) -> Outcome:
    """Name each missing setting. A run started by hand fails; a merge or comment just skips."""
    environ = environment()
    by_hand = environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
    missing = missing_settings(environ, claude=by_hand)
    _write_output("ready", "false" if missing else "true")
    outcome = Outcome()
    if not missing:
        outcome.say("Every variable and secret the architecture review needs is set.")
        return outcome
    names = ", ".join(missing)
    if not by_hand:
        outcome.say(f"Architecture review skipped. Missing: {names}. See {GUIDE}.")
        return outcome
    outcome.warn(f"The architecture review cannot start. Missing: {names}. See {GUIDE}.")
    outcome.code = 1
    return outcome


def _cmd_draft(args: argparse.Namespace) -> Outcome:
    """`draft`: post the report text on standard input as the reviewer's draft."""
    return post_draft(_context(), args.issue, sys.stdin.read())


def _cmd_files(_args: argparse.Namespace) -> Outcome:
    """`files`: the source files the review must read, from the checkout (no GitHub needed)."""
    project = load_project(Path.cwd())
    outcome = Outcome()
    for path in source_files(tracked_files(Path.cwd()), project.secrets):
        outcome.say(path)
    return outcome


def _cmd_unfinished(args: argparse.Namespace) -> Outcome:
    """`unfinished`: mark the report issue as not finished, after a run that died."""
    reason = "the run stopped before it could post a report (see the workflow run)."
    return fail_unfinished(_context(), args.issue, reason)


def _event() -> dict[str, Any]:
    """The JSON event that started the workflow."""
    with open(environment()["GITHUB_EVENT_PATH"], encoding="utf-8") as file:
        return cast(dict[str, Any], json.load(file))


def _cmd_raise(_args: argparse.Namespace) -> Outcome:
    """`raise`: act on the `/raise` comment that started the workflow."""
    event = _event()
    issue = cast(dict[str, Any], event.get("issue") or {})
    data = cast(dict[str, Any], event.get("comment") or {})
    user = cast(dict[str, Any], data.get("user") or {})
    comment = Comment(int(data["id"]), str(data.get("body") or ""), str(user.get("login", "")))
    return raise_findings(_context(), int(issue["number"]), comment)


def main() -> None:
    """Console entry point `harness-architecture-review`. Exit 0 ok, 1 refused, 2 usage."""
    commands = {
        "start": _cmd_start,
        "settings": _cmd_settings,
        "draft": _cmd_draft,
        "files": _cmd_files,
        "unfinished": _cmd_unfinished,
        "raise": _cmd_raise,
    }
    parser = argparse.ArgumentParser(prog="harness-architecture-review")
    parser.add_argument("command", choices=list(commands))
    parser.add_argument("issue", nargs="?", type=int, default=0)
    args = parser.parse_args()
    if args.command in ("draft", "unfinished") and not args.issue:
        parser.error(f"{args.command} needs the report issue number")
    try:
        outcome = commands[args.command](args)
    except (ProjectConfigError, GitHubError, ValueError) as error:
        fail(error, 1)
    finish(outcome)
