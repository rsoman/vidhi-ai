"""The review on GitHub: which events start one, what it needs, the run and the
clean-up after it.
"""

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, cast

from vidhi.adapters.claude_cli import ClaudeOutput, result_message, run_claude_process
from vidhi.adapters.git import replace_folder_from
from vidhi.config.env import environment
from vidhi.core.claude_sign_in import SignIn, kind_given, secret_problem
from vidhi.core.constants import DISPUTED_LABEL, PIPELINE_LABEL, STUCK_LABEL
from vidhi.core.context import PrContext
from vidhi.core.github import GitHubError, LabelEvent, PullRequest, ReviewGitHub
from vidhi.core.ledger import Ledger
from vidhi.core.outcome import Outcome
from vidhi.core.project import Project
from vidhi.core.rule_request import is_rule_change
from vidhi.core.run_record import outcome_of
from vidhi.core.spec_pr import is_spec_pr, review_step
from vidhi.core.team_message import YOUR_TURN
from vidhi.services.owner_commands import apply_owner_commands
from vidhi.services.run_by import ran_by_from_environment
from vidhi.services.run_step import ClaudeRun, RunPlace, run_step
from vidhi.services.sign_in import run_sign_in
from vidhi.services.team_box import BoxError

# The label the owner adds to ask for another review.
RE_REVIEW = "re-review"
AGAIN = f"Add the `{RE_REVIEW}` label to ask for the review again."
# The repository variable that switches automatic review off.
AUTO_VARIABLE = "VIDHI_AUTO_REVIEW"
OFF = frozenset({"off", "false"})
ON = frozenset({"", "on", "true"})
# The pull request events that start a review. "labeled" counts only for RE_REVIEW.
STARTING_ACTIONS = frozenset({"opened", "ready_for_review", "labeled"})
PR_EVENTS = frozenset({"pull_request", "pull_request_target"})
# What the review needs, as the workflow hands it over: (kind, name) in the order named.
NEEDED = (
    ("secret", "VIDHI_AGENT_KEY"),
    ("variable", "VIDHI_AGENT_APP_ID"),
    ("variable", "HARNESS_OWNER"),
)
GUIDE = "docs/setup-guide.md (step 6, GitHub settings this version needs)"
# Every note the review leaves starts its own marker, so it is found again (one fork note only)
# and never mistaken for a run record or the ledger.
NOTE_MARKER = "<!-- vidhi-review-note kind={kind} -->"
# What Claude Code says when the subscription token is refused. Inferred from Claude Code's messages
# for a bad or expired login ("Invalid API key · Please run /login", "OAuth token has expired", "API
# Error: 401 ... authentication_error"); not a documented contract.
CLAUDE_REFUSED = re.compile(
    r"invalid api key|oauth token|authentication_error|failed to authenticate|run /login|\b401\b"
    r"|credit balance is too low|spend(?:ing)? limit",
    re.IGNORECASE,
)
# Labels harness-ledger itself sets and clears under its own rules, with the same App token as the
# review. They are the harness's changes, not the reviewer's, so they are never put back.
HARNESS_LABELS = frozenset({DISPUTED_LABEL, STUCK_LABEL})
# The settings folders a review takes from the default branch, never from the PR: the PR's own
# copies could loosen its review or add a Claude Code hook that runs with the review's tokens.
BASE_SETTINGS = (".harness", ".claude")
# The time limit of one review, in minutes, when the workflow sets none.
DEFAULT_MINUTES = 45


@dataclass(frozen=True)
class Decision:
    """What an event does: review, note a fork or skip, and why. owner_fix marks a setting the owner
    must correct.
    """

    action: str
    reason: str
    owner_fix: bool = False


def decide(  # noqa: PLR0913
    event_name: str,
    event: Mapping[str, Any],
    pr: PullRequest,
    *,
    repository: str,
    auto_review: str,
    files: Sequence[str] = (),
) -> Decision:
    """Whether this event starts a review of the PR. A review asked for by hand always counts."""
    by_hand = event_name == "workflow_dispatch"
    if not by_hand:
        if event_name not in PR_EVENTS:
            return Decision("skip", f"{event_name} events do not start a review.")
        switch = auto_review.strip().lower()
        if switch not in ON | OFF:
            reason = f"{AUTO_VARIABLE} is {auto_review!r}: set it to on or off (empty means on)."
            return Decision("skip", reason, owner_fix=True)
        refusal = _automatic_refusal(event, switch)
        if refusal:
            return Decision("skip", refusal)
        # The pipeline runs its own review; a person can still ask for one with the label.
        if PIPELINE_LABEL in pr.labels and event.get("action") != "labeled":
            reason = f"PR {pr.number} is the pipeline's, which reviews it itself."
            return Decision("skip", reason)
    if pr.state != "open":
        return Decision("skip", f"PR {pr.number} is {'merged' if pr.merged else 'closed'}.")
    if pr.draft and not by_hand and not is_spec_pr(files):
        return Decision("skip", f"PR {pr.number} is a draft; mark it ready to start a review.")
    if not pr.head_repo or pr.head_repo.lower() != repository.lower():
        return Decision("fork-note", f"PR {pr.number} comes from a fork.")
    if not by_hand and is_rule_change(pr.head_ref, list(files)):
        return Decision("skip", f"PR {pr.number} only adds a rule, which the owner reads.")
    how = "by hand" if by_hand else str(event.get("action"))
    return Decision("review", f"Review of PR {pr.number} starts ({how}).")


def _automatic_refusal(event: Mapping[str, Any], switch: str) -> str | None:
    """Why this pull request event does not start a review on its own, or None if it does.
    switch is the off switch's value, already trimmed, lower-case and known to be on or off."""
    if switch in OFF:
        return f"Automatic review is off ({AUTO_VARIABLE}). A review started by hand still runs."
    action = str(event.get("action", ""))
    if action not in STARTING_ACTIONS:
        return f"The {action or 'unknown'} event does not start a review."
    if action == "labeled":
        label = str(cast(dict[str, Any], event.get("label") or {}).get("name", ""))
        if label != RE_REVIEW:
            return f"The label {label!r} does not start a review."
        sender = cast(dict[str, Any], event.get("sender") or {})
        login, kind = str(sender.get("login", "")), str(sender.get("type", ""))
        if kind == "Bot" or login.endswith("[bot]"):
            return (
                f"The {RE_REVIEW} label from {login or 'a bot'} starts nothing; a person adds it."
            )
    return None


def missing_settings(environ: Mapping[str, str]) -> list[str]:
    """Each missing or unusable setting, by name and never by value."""
    sign_in_secret = secret_problem(environ)
    missing: list[str] = [sign_in_secret] if sign_in_secret else []
    for kind, name in NEEDED:
        value = environ.get(name, "").strip()
        if not value:
            missing.append(f"{kind} {name}")
        elif name == "VIDHI_AGENT_APP_ID" and not value.isdigit():
            missing.append(f"{kind} {name} (must be the App's numeric ID)")
    return missing


def post_fork_note(github: ReviewGitHub, pr: int, *, trusted: frozenset[str]) -> bool:
    """Leave the note about forks once. True if it was posted now."""
    marker = NOTE_MARKER.format(kind="fork")
    if any(c.author in trusted and marker in c.body for c in github.comments(pr)):
        return False
    github.create_comment(
        pr,
        f"{YOUR_TURN}\n\n{marker}\nThis pull request comes from a fork, and vidhi reviews run "
        "only for branches in this repository: a fork's PR must not spend the owner's Claude "
        "subscription or reach the project's secrets.\n\n"
        "Owner: to have this change reviewed, push its commits to a branch in this repository "
        f"and open a PR from that branch, or review it on your own computer with "
        f"`harness-step review {pr}`.",
    )
    return True


class TimedClaude:
    """Runs Claude with a time limit and remembers what the last run printed."""

    def __init__(
        self,
        timeout_s: float,
        *,
        runner: Callable[..., ClaudeOutput] = run_claude_process,
    ) -> None:
        """Keep the limit and the runner; no run yet."""
        self.timeout_s = timeout_s
        self.runner = runner
        self.last: ClaudeOutput | None = None
        # Why the container stopped the last run, or "".
        self.failed = ""

    def __call__(self, command: list[str], env: dict[str, str]) -> str:
        """Run Claude through the runner with the limit, remember the result, return the output."""
        self.last, self.failed = None, ""
        try:
            self.last = self.runner(command, env, timeout_s=self.timeout_s)
        except BoxError as error:
            self.last, self.failed = error.output, str(error)
            raise
        return self.last.stdout


def _review_refusal(state: PullRequest, pr: int, problems: list[str], signed: SignIn) -> str:
    """Why this PR cannot be reviewed now, or empty when it can."""
    if state.state != "open":
        return f"PR {pr} is {'merged' if state.merged else 'closed'}."
    if problems:
        lines = "\n".join(f"- {problem}" for problem in problems)
        return f"the project's harness setup has problems (harness-doctor):\n\n{lines}"
    return signed.problem


def review_on_github(
    pr: int,
    context: PrContext[ReviewGitHub],
    run: ClaudeRun[TimedClaude],
    *,
    agent_login: str,
    problems: list[str],
) -> Outcome:
    """Run one review of a PR and clean up after it. An unfinished run does not change the findings
    list.
    """
    outcome = Outcome()
    github, project = context.github, context.project
    signed = run_sign_in(environment())
    try:
        state = github.pull_request(pr)
        refusal = _review_refusal(state, pr, problems, signed)
        if refusal:
            _note(github, pr, "refused", f"The review did not start: {refusal}", outcome)
            outcome.code = 1
            return outcome
        # This token may not open issues, so a /defer is left to the pipeline or a local step.
        commands = apply_owner_commands(context, pr=pr, defer=False)
        outcome.include(commands)
        if commands.code:
            outcome.code = 1
            return outcome
        if RE_REVIEW in state.labels:
            github.remove_label(pr, RE_REVIEW)
        ledger = _ledger_comment(github, project, pr)
        seen = len(github.label_events(pr))
    except GitHubError as error:
        return github_refused(error)
    try:
        asked = replace(run, sign_in=signed)
        kind = review_step(github.changed_files(pr))
        step = run_step(kind, pr, context, asked, commands=False)
        outcome.include(step)
        outcome.code = step.code
        unfinished = _stopped(run.claude.failed) or _unfinished(run.claude.last)
        if unfinished is not None:
            _restore_ledger(github, project, pr, ledger)
            if unfinished.note:
                _note(github, pr, "unfinished", unfinished.note, outcome)
            outcome.warn(unfinished.message)
            outcome.code = 1
        elif step.code:
            why = "\n".join(line.text for line in step.lines if line.error)
            github.create_comment(
                pr, f"{YOUR_TURN}\n\n{NOTE_MARKER.format(kind='unfinished')}\n{why}\n\n{AGAIN}"
            )
    except GitHubError as error:
        refused = github_refused(error)
        outcome.include(refused)
        outcome.code = refused.code
    finally:
        # Always, even when something above raised: put back the label changes the agent made.
        _put_back_labels(github, pr, seen, agent_login, outcome)
    return outcome


@dataclass(frozen=True)
class _Unfinished:
    """Why a run did not finish: the message for the run's log, and the note for the PR ("" for
    none)."""

    message: str
    note: str


def _stopped(why: str) -> _Unfinished | None:
    """The review the container stopped, or None when it did not."""
    if not why:
        return None
    note = f"The review did not finish: {why} No findings were recorded. {AGAIN}"
    return _Unfinished(why, note)


def _unfinished(output: ClaudeOutput | None) -> _Unfinished | None:
    """Why the review did not finish, or None."""
    if output is None:
        return None
    if output.timed_out:
        return _Unfinished(
            "The review reached its time limit and was stopped.",
            f"The review did not finish: it reached its time limit, so no findings were "
            f"recorded. {AGAIN}",
        )
    result = result_message(output.stdout)
    said = output.stderr + ("" if result is None else str(result.get("result", "")))
    if result is not None and outcome_of(result) == "stuck":
        return _Unfinished(
            "The review reached its turn cap.",
            f"The review did not finish: it reached its turn cap, so no findings were recorded. "
            f"{AGAIN}",
        )
    failed = result is None or outcome_of(result) != "ok" or bool(result.get("is_error"))
    if failed and CLAUDE_REFUSED.search(said):
        refused = kind_given(environment()).refused
        return _Unfinished(f"{refused} Recorded findings are unchanged.", "")
    if failed:
        return _Unfinished("The review ended with an error; recorded findings are unchanged.", "")
    return None


def github_refused(error: GitHubError) -> Outcome:
    """Name a GitHub refusal of the team's token, or report another GitHub failure; code 1."""
    outcome = Outcome(code=1)
    if error.status in (401, 403):
        outcome.warn(
            f"GitHub refused the team's access (the agent App's token): {error}. Check the "
            "VIDHI_AGENT_APP_ID variable, the VIDHI_AGENT_KEY secret and that the App is "
            "installed on this repository."
        )
    else:
        outcome.warn(f"GitHub failed during the review: {error}")
    return outcome


def _note(github: ReviewGitHub, pr: int, kind: str, text: str, outcome: Outcome) -> None:
    """Post one of the review's notes, with its marker, and add it to the run's log."""
    outcome.warn(text)
    github.create_comment(pr, f"{YOUR_TURN}\n\n{NOTE_MARKER.format(kind=kind)}\n{text}")


def _ledger_comment(github: ReviewGitHub, project: Project, pr: int) -> tuple[int, str] | None:
    """The id and text of this project's ledger comment on pr, or None when there is none."""
    for comment_id, body in github.list_comments(pr):
        if Ledger.from_comment(body, project=project.id) is not None:
            return comment_id, body
    return None


def _restore_ledger(
    github: ReviewGitHub, project: Project, pr: int, before: tuple[int, str] | None
) -> None:
    """Put the findings list back as it was before the run."""
    now = _ledger_comment(github, project, pr)
    if before is not None:
        if now is None or now[1] != before[1]:
            github.update_comment(before[0], before[1])
    elif now is not None:
        github.delete_comment(now[0])


def _put_back_labels(
    github: ReviewGitHub, pr: int, seen: int, agent_login: str, outcome: Outcome
) -> None:
    """Undo the label changes the agent made, because a token that can comment can also change
    labels.
    """
    try:
        changes = [
            e
            for e in github.label_events(pr)[seen:]
            if e.actor == agent_login and e.label not in HARNESS_LABELS
        ]
        for event in reversed(changes):
            _undo(github, pr, event)
        if changes:
            outcome.warn(f"Put back {len(changes)} label change(s) the review made.")
    except GitHubError as error:
        outcome.warn(f"Could not check the labels after the review: {error}")


def _undo(github: ReviewGitHub, pr: int, event: LabelEvent) -> None:
    """Reverse one label change."""
    if event.action == "labeled":
        github.remove_label(pr, event.label)
    else:
        github.add_labels(pr, [event.label])


def use_default_branch_settings(repo: Path, ref: str) -> None:
    """Use the default branch's rules and settings, so a PR cannot weaken its own review."""
    for folder in BASE_SETTINGS:
        replace_folder_from(repo, ref, folder)


def place_from_env(environ: Mapping[str, str]) -> RunPlace:
    """Where this run is, from the workflow's settings. The log is kept only for a private
    repository.
    """
    server = environ.get("GITHUB_SERVER_URL", "https://github.com")
    repository, run_id = environ.get("GITHUB_REPOSITORY", ""), environ.get("GITHUB_RUN_ID", "")
    url = f"{server}/{repository}/actions/runs/{run_id}" if repository and run_id else ""
    return RunPlace(
        ran_on="github",
        run_url=url,
        keep_transcript=environ.get("VIDHI_REPO_PRIVATE", "") == "true",
        ran_by=ran_by_from_environment(environ),
    )
