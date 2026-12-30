"""harness-pipeline: the pipeline on GitHub, run by step.yml.

harness-pipeline accept      queue the feature an event starts or continues
harness-pipeline claim       take a feature and its next step
harness-pipeline run         run that step, then ask for the next run or stop
harness-pipeline dispatch    start the next run
harness-pipeline abort       release a feature whose run died
harness-pipeline interview   act on an interview issue
harness-pipeline interview-failed   say what a failed interview run left undone
harness-pipeline onboard     act on an onboarding issue
harness-pipeline walkthrough         explain a PR an approver asked about
harness-pipeline walkthrough-failed  say on the PR that a walkthrough did not finish
"""

import argparse
import json
import os
from pathlib import Path
from typing import Any, cast

from vidhi.adapters.github_pipeline import PipelineClient
from vidhi.cli.claude_run import claude_run_from_environment
from vidhi.cli.output import fail, finish
from vidhi.config.env import (
    approvers,
    environment,
    generic_dir,
    take_workflow_approvers,
    trusted_accounts,
)
from vidhi.core.context import PrContext
from vidhi.core.github import GitHubError, PipelineGitHub
from vidhi.core.ledger import LedgerError
from vidhi.core.outcome import Outcome
from vidhi.core.pipeline import Trigger, read_trigger
from vidhi.core.project import ProjectConfigError, load_project
from vidhi.core.run_record import vidhi_version
from vidhi.services.ask_walkthrough import (
    ask_walkthrough,
    report_blocked,
    report_unfinished,
    run_walkthrough,
    take_default_branch_settings,
)
from vidhi.services.doctor import check_project
from vidhi.services.interview import run_interview
from vidhi.services.interview_failed import report_failed
from vidhi.services.onboarding import run_onboarding
from vidhi.services.pipeline import accept
from vidhi.services.pipeline_merged import mark_merged
from vidhi.services.pipeline_run import Claim, Dispatch, abort, claim, run_claimed
from vidhi.services.run_start import next_title, send_run, start_run

# The caller file a project copies; a continuation starts it again.
CALLER = "vidhi-pipeline.yml"


def _client(token_name: str) -> PipelineClient:
    """A client for GITHUB_REPOSITORY with the token in token_name; exits 2 when either is unset."""
    env = environment()
    token, repository = env.get(token_name, ""), env.get("GITHUB_REPOSITORY", "")
    if not token or not repository:
        fail(f"Set GITHUB_REPOSITORY and {token_name}.", 2)
    return PipelineClient(token=token, repository=repository)


def _context() -> PrContext[PipelineGitHub]:
    """The project in the current folder, its GitHub client as the agent App, and who counts."""
    return _app_context()


def _app_context() -> PrContext[PipelineClient]:
    """_context with the concrete client, for the interview, which also reads one comment by id."""
    project = load_project(Path.cwd())
    take_workflow_approvers(project)
    people = (approvers(project), trusted_accounts(project))
    return PrContext(project, _client("GH_TOKEN"), *people, _run_url())


def _send(inputs: dict[str, str]) -> None:
    """Start the project's pipeline file with the workflow's own token, which may start runs; the
    agent App's may not."""
    ref = environment().get("VIDHI_DEFAULT_BRANCH", "main")
    _client("VIDHI_DISPATCH_TOKEN").dispatch(CALLER, ref=ref, inputs=inputs)


def _dispatch() -> Dispatch:
    """Start the next run for a feature (0 for the next one waiting)."""

    def start(feature: int, hops: int) -> None:
        """Name the run and start it."""
        start_run(_context(), feature, hops, _send)

    return start


def _run_url() -> str:
    """The web address of this run, or "" outside GitHub Actions."""
    env = environment()
    server, repository = env.get("GITHUB_SERVER_URL", ""), env.get("GITHUB_REPOSITORY", "")
    run = env.get("GITHUB_RUN_ID", "")
    return f"{server}/{repository}/actions/runs/{run}" if server and run else ""


def _write_outputs(values: dict[str, str]) -> None:
    """Hand values to later steps through the file Actions names in GITHUB_OUTPUT (if any)."""
    path = environment().get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as file:
            file.writelines(f"{name}={value}\n" for name, value in values.items())


def _cmd_accept(_args: argparse.Namespace) -> Outcome:
    """`accept`: act on the event that started the workflow."""
    env = environment()
    with open(env["GITHUB_EVENT_PATH"], encoding="utf-8") as file:
        event = cast(dict[str, Any], json.load(file))
    trigger = read_trigger(env.get("GITHUB_EVENT_NAME", ""), event)
    if trigger is None:
        outcome = Outcome()
        outcome.say("This event starts nothing.")
        return outcome
    enabled = env.get("VIDHI_PIPELINE", "") == "on"
    if trigger.kind == "walkthrough":
        return _ask_walkthrough(trigger, enabled=enabled)
    accepted = accept(_context(), trigger, enabled=enabled)
    _write_outputs({"queued": "true" if accepted.queued else "false"})
    if accepted.queued:
        accepted.outcome.include(start_run(_context(), 0, 0, _send))
    return accepted.outcome


def _ask_walkthrough(trigger: Trigger, *, enabled: bool) -> Outcome:
    """Act on a /walkthrough comment: reply, or let the walkthrough job start."""
    asked = ask_walkthrough(
        _context(),
        trigger.number,
        author=trigger.comment.author,
        enabled=enabled,
        on_pr=trigger.on_pr,
    )
    _write_outputs({"walkthrough": str(trigger.number) if asked.start else ""})
    return asked.outcome


def _cmd_walkthrough(args: argparse.Namespace) -> Outcome:
    """`walkthrough`: run the walkthrough step on the PR."""
    root = Path.cwd()
    take_default_branch_settings(root, f"origin/{os.environ['VIDHI_DEFAULT_BRANCH']}")
    problems = check_project(root, generic_dir=generic_dir(), running_version=vidhi_version())
    if problems:
        report_blocked(_context(), args.pr, problems)
        return Outcome()
    return run_walkthrough(_context(), args.pr, claude_run_from_environment(root))


def _cmd_walkthrough_failed(args: argparse.Namespace) -> Outcome:
    """`walkthrough-failed`: say on the PR that the walkthrough did not finish."""
    report_unfinished(_context(), args.pr)
    return Outcome()


def _cmd_claim(args: argparse.Namespace) -> Outcome:
    """`claim`: take the feature and step, and hand them to the workflow. `claimed` is written as
    soon as the slot is taken, so the clean-up knows what to release if anything later fails."""
    taken = claim(
        _context(),
        args.feature,
        hops=args.hops,
        dispatch=_dispatch(),
        enabled=environment().get("VIDHI_PIPELINE", "") == "on",
        on_taken=lambda feature: _write_outputs({"claimed": str(feature)}),
        title=args.title,
        run_url=_run_url(),
    )
    if taken.feature:
        _write_outputs(
            {
                "feature": str(taken.feature),
                "pr": str(taken.pr or 0),
                "step": taken.step,
                "ref": taken.ref,
            }
        )
    return taken.outcome


def _cmd_run(args: argparse.Namespace) -> Outcome:
    """Run the claimed step. A project whose harness versions disagree is refused."""
    root = Path.cwd()
    problems = check_project(root, generic_dir=generic_dir(), running_version=vidhi_version())
    if problems:
        fail("The step did not start: " + " ".join(problems), 1)
    run = claude_run_from_environment(root)
    taken = Claim(feature=args.feature, pr=args.pr or None, step=args.step, hops=args.hops)
    return run_claimed(_context(), run, taken, dispatch=_ask_for_next)


def _cmd_interview(args: argparse.Namespace) -> Outcome:
    """Act on one interview event. --comment 0 means a label."""
    root = Path.cwd()
    problems = check_project(root, generic_dir=generic_dir(), running_version=vidhi_version())
    if problems:
        fail("The interview did not start: " + " ".join(problems), 1)
    return run_interview(
        _app_context(),
        args.issue,
        comment_id=args.comment or None,
        run=claude_run_from_environment(root),
        label=args.label,
    )


def _cmd_interview_failed(args: argparse.Namespace) -> Outcome:
    """Say what a failed or cancelled interview job left undone."""
    return report_failed(
        _app_context(),
        args.issue,
        comment_id=args.comment or None,
        run_url=_run_url(),
        label=args.label,
        ran=args.ran,
    )


def _cmd_onboard(args: argparse.Namespace) -> Outcome:
    """Act on one onboarding event. --comment 0 means a label."""
    root = Path.cwd()
    problems = check_project(root, generic_dir=generic_dir(), running_version=vidhi_version())
    if problems:
        fail("The onboarding did not start: " + " ".join(problems), 1)
    return run_onboarding(
        _app_context(),
        args.issue,
        comment_id=args.comment or None,
        run=claude_run_from_environment(root),
    )


def _ask_for_next(feature: int, hops: int) -> None:
    """Note the next run and its name for a later step to start: the step that runs Claude holds
    no token that may start runs."""
    title = next_title(_context(), feature)
    _write_outputs({"next_feature": str(feature), "next_hops": str(hops), "next_title": title})


def _cmd_dispatch(args: argparse.Namespace) -> Outcome:
    """`dispatch`: start the next run that `run` asked for."""
    try:
        send_run(_send, args.feature, args.hops, args.title)
    except GitHubError as error:
        # The clean-up job, which runs in a clean checkout, tells the owner.
        _write_outputs({"refused": " ".join(str(error).split())})
        raise
    return Outcome()


def _cmd_merged(_args: argparse.Namespace) -> Outcome:
    """`merged`: show the PRs that a push to the default branch merged as done."""
    return mark_merged(_app_context(), environment()["GITHUB_SHA"])


def _cmd_abort(args: argparse.Namespace) -> Outcome:
    """`abort`: release a feature whose run job failed or was cancelled."""
    return abort(_context(), args.feature, dispatch=_dispatch(), why=args.why)


def main() -> None:
    """Console entry point `harness-pipeline`. Exit 0 ok, 1 refused or failed, 2 usage."""
    commands = {
        "accept": _cmd_accept,
        "claim": _cmd_claim,
        "run": _cmd_run,
        "dispatch": _cmd_dispatch,
        "abort": _cmd_abort,
        "merged": _cmd_merged,
        "interview": _cmd_interview,
        "interview-failed": _cmd_interview_failed,
        "onboard": _cmd_onboard,
        "walkthrough": _cmd_walkthrough,
        "walkthrough-failed": _cmd_walkthrough_failed,
    }
    parser = argparse.ArgumentParser(prog="harness-pipeline")
    parser.add_argument("command", choices=list(commands))
    parser.add_argument("--feature", type=int, default=0)
    parser.add_argument("--pr", type=int, default=0)
    parser.add_argument("--step", default="")
    parser.add_argument("--title", default="")
    parser.add_argument("--why", default="")
    parser.add_argument("--hops", type=int, default=0)
    parser.add_argument("--issue", type=int, default=0)
    parser.add_argument("--comment", type=int, default=0)
    parser.add_argument("--label", default="")
    parser.add_argument("--ran", default="failure")
    args = parser.parse_args()
    try:
        outcome = commands[args.command](args)
    except (ProjectConfigError, GitHubError, LedgerError, ValueError) as error:
        fail(error, 1)
    finish(outcome)
