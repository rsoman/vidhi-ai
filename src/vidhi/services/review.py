"""The independent review on GitHub: which events start one, what it needs, and the review run
itself with its clean-up. The command is vidhi.cli.review (`harness-review`).

Why in tested code and not workflow script: the rules (which events count, who may ask, what a
review that did not finish leaves behind) are tested here like the rest of the harness, and the
caller and the workflow hold no review logic. Claude itself runs only inside run_step, exactly as
`harness-step review N` runs it on the owner's computer.
"""

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from vidhi.adapters.claude_cli import ClaudeOutput, result_message, run_claude_process
from vidhi.adapters.git import replace_folder_from
from vidhi.core.constants import DISPUTED_LABEL, PIPELINE_LABEL, STUCK_LABEL
from vidhi.core.context import PrContext
from vidhi.core.github import GitHubError, LabelEvent, PullRequest, ReviewGitHub
from vidhi.core.ledger import Ledger
from vidhi.core.outcome import Outcome
from vidhi.core.project import Project
from vidhi.core.run_record import outcome_of
from vidhi.core.spec_pr import is_spec_pr, review_step
from vidhi.services.owner_commands import apply_owner_commands
from vidhi.services.run_by import ran_by_from_environment
from vidhi.services.run_step import ClaudeRun, RunPlace, run_step

# The label the owner adds to ask for another review.
RE_REVIEW = "re-review"
# The repository variable that switches automatic review off.
AUTO_VARIABLE = "VIDHI_AUTO_REVIEW"
OFF = frozenset({"off", "false"})
ON = frozenset({"", "on", "true"})
# The pull request events that start a review. "labeled" counts only for RE_REVIEW.
STARTING_ACTIONS = frozenset({"opened", "ready_for_review", "labeled"})
PR_EVENTS = frozenset({"pull_request", "pull_request_target"})
# What the review needs, as the workflow hands it over: (kind, name) in the order named.
NEEDED = (
    ("secret", "CLAUDE_CODE_OAUTH_TOKEN"),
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
    r"invalid api key|oauth token|authentication_error|failed to authenticate|run /login|\b401\b",
    re.IGNORECASE,
)
# Labels harness-ledger itself sets and clears under its own rules, with the same App token as the
# review. They are the harness's changes, not the reviewer's, so they are never put back.
HARNESS_LABELS = frozenset({DISPUTED_LABEL, STUCK_LABEL})
# The settings folders a review takes from the default branch, never from the PR (owner decision
# 2026-12-15, PR 43): the PR's own copies could loosen its review or add a Claude Code hook that
# runs with the review's tokens.
BASE_SETTINGS = (".harness", ".claude")
# The time limit of one review, in minutes, when the workflow sets none.
DEFAULT_MINUTES = 45


@dataclass(frozen=True)
class Decision:
    """What one event does: "review", "fork-note" or "skip", and why, for the run's log.

    owner_fix is True when the skip is a setting the owner must correct (an unusable switch
    value), so the run shows red instead of passing quietly.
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
    """Whether this event starts a review of pr, which changes these files.

    Why: the caller's triggers are broad (every label, every opened PR), so the rules that pick
    the events that count live here, where they are tested.

    How:
    1. a review asked for by hand (workflow_dispatch) always counts, even with automatic review off;
    2. a pull request event counts only for opened, ready_for_review, or the re-review label; the
       label counts only when a person added it, never a bot such as the agent App; automatic review
       switched off stops all of these, and a value that is neither on nor off stops them too,
       saying what to set, so a typo cannot spend the subscription;
    3. any other event counts for nothing;
    4. a PR the pipeline works on is not reviewed on its own, since the pipeline reviews it;
    5. then the PR itself: closed or merged, or a draft for an automatic start, starts nothing,
       except a spec PR, which QA reviews while it is still a draft; a head branch outside this
       repository (a fork, or a deleted fork) gets the fork note instead of a review.
    Nothing here looks at who wrote the PR, so a person's PR is reviewed like the team's.
    """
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
    """Each secret or setting the review needs that is missing or unusable, named by kind and name
    only, never by value.

    How: every name in NEEDED must be set to something other than spaces; the App ID must also be
    digits, since create-github-app-token would fail later with a less clear message.
    """
    missing: list[str] = []
    for kind, name in NEEDED:
        value = environ.get(name, "").strip()
        if not value:
            missing.append(f"{kind} {name}")
        elif name == "VIDHI_AGENT_APP_ID" and not value.isdigit():
            missing.append(f"{kind} {name} (must be the App's numeric ID)")
    return missing


def post_fork_note(github: ReviewGitHub, pr: int, *, trusted: frozenset[str]) -> bool:
    """Leave the fork note on pr once; True when it was posted now.

    Why once: each later event on the PR would add the same note again. Only a note from a
    trusted account counts as already posted, so someone else posting the marker cannot stop it.
    """
    marker = NOTE_MARKER.format(kind="fork")
    if any(c.author in trusted and marker in c.body for c in github.comments(pr)):
        return False
    github.create_comment(
        pr,
        f"{marker}\nThis pull request comes from a fork, and vidhi reviews run only for "
        "branches in this repository: a fork's PR must not spend the owner's Claude "
        "subscription or reach the project's secrets.\n\n"
        "Owner: to have this change reviewed, push its commits to a branch in this repository "
        f"and open a PR from that branch, or review it on your own computer with "
        f"`harness-step review {pr}`.",
    )
    return True


class TimedClaude:
    """The Claude runner run_step calls, with a time limit and a memory of the last run.

    Why: run_step only needs the output, but the review on GitHub must also know whether the run was
    stopped at its time limit and what Claude said when it failed. runner is run_claude_process in
    real use and a stand-in in tests.
    """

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

    def __call__(self, command: list[str], env: dict[str, str]) -> str:
        """Run Claude through the runner with the limit, remember the result, return the output."""
        self.last = self.runner(command, env, timeout_s=self.timeout_s)
        return self.last.stdout


def review_on_github(
    pr: int,
    context: PrContext[ReviewGitHub],
    run: ClaudeRun[TimedClaude],
    *,
    agent_login: str,
    problems: list[str],
) -> Outcome:
    """Run one review of pr on GitHub and clean up after it; the outcome carries the exit code.

    context holds the project, its GitHub client and who counts; run says how Claude starts, with a
    runner that remembers its last run (TimedClaude). problems are harness-doctor's findings for the
    checked-out project: any of them refuses the review. agent_login is the agent App's bot login,
    whose label changes are put back.

    How:
    1. refuse, with a note and no Claude work, when the PR is no longer open or the project's
       harness versions disagree;
    2. apply the owner's waiting `block`, `/uphold` and `/dismiss` commands (apply_owner_commands),
       before anything is remembered, so the ledger saved in step 4 already holds those decisions
       and putting it back after an unfinished run cannot undo them while their replies stay; a
       ledger that cannot be read or saved stops here, before Claude, with nothing applied;
    3. take the re-review label off, so the owner can add it again;
    4. remember the ledger comment and how many label changes the PR has had;
    5. run the review step through run_step (QA's spec review for a spec PR, the lead engineer's
       review for any other), exactly as harness-step does, with the plugin folder,
       the place (for the run record and transcript) and the limit, but without applying owner
       commands again: one posted since step 2 waits for the next step, so it is never applied by
       a run whose ledger changes may be put back;
    6. if the run did not finish (time limit, turn cap, Claude refused, no result), put the ledger
       back as it was in step 4, so it records no findings from this run, and say why: a note on
       the PR for the time limit and turn cap, a named message for a refused token;
    7. a GitHub refusal of the team's token is named as such;
    8. always, put back label changes the agent made during the run.
    """
    outcome = Outcome()
    github, project = context.github, context.project
    try:
        state = github.pull_request(pr)
        if state.state != "open":
            word = "merged" if state.merged else "closed"
            _note(github, pr, "refused", f"The review did not start: PR {pr} is {word}.", outcome)
            outcome.code = 1
            return outcome
        if problems:
            lines = "\n".join(f"- {problem}" for problem in problems)
            _note(
                github,
                pr,
                "refused",
                "The review did not start: the project's harness setup has problems "
                f"(harness-doctor):\n\n{lines}",
                outcome,
            )
            outcome.code = 1
            return outcome
        commands = apply_owner_commands(context, pr=pr)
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
        step = run_step(review_step(github.changed_files(pr)), pr, context, run, commands=False)
        outcome.include(step)
        outcome.code = step.code
        unfinished = _unfinished(run.claude.last)
        if unfinished is not None:
            _restore_ledger(github, project, pr, ledger)
            if unfinished.note:
                _note(github, pr, "unfinished", unfinished.note, outcome)
            outcome.warn(unfinished.message)
            outcome.code = 1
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


def _unfinished(output: ClaudeOutput | None) -> _Unfinished | None:
    """Why the review did not finish, or None if it finished (or never ran, when run_step
    refused before Claude and said why itself).

    How: a run stopped at the time limit, or one whose result says the turn cap was reached, gets a
    note naming that and how to ask again. Error text or an error result that matches CLAUDE_REFUSED
    is a refused subscription token. Any other run without a clean result is an error, named in the
    log.
    """
    if output is None:
        return None
    again = f"Add the `{RE_REVIEW}` label to ask for the review again."
    if output.timed_out:
        return _Unfinished(
            "The review reached its time limit and was stopped.",
            f"The review did not finish: it reached its time limit, so no findings were "
            f"recorded. {again}",
        )
    result = result_message(output.stdout)
    said = output.stderr + ("" if result is None else str(result.get("result", "")))
    if result is not None and outcome_of(result) == "stuck":
        return _Unfinished(
            "The review reached its turn cap.",
            f"The review did not finish: it reached its turn cap, so no findings were recorded. "
            f"{again}",
        )
    failed = result is None or outcome_of(result) != "ok" or bool(result.get("is_error"))
    if failed and CLAUDE_REFUSED.search(said):
        return _Unfinished(
            "Claude refused the subscription token: renew CLAUDE_CODE_OAUTH_TOKEN "
            "(`claude setup-token`) and update the repository secret. Recorded findings are "
            "unchanged.",
            "",
        )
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
    github.create_comment(pr, f"{NOTE_MARKER.format(kind=kind)}\n{text}")


def _ledger_comment(github: ReviewGitHub, project: Project, pr: int) -> tuple[int, str] | None:
    """The id and text of this project's ledger comment on pr, or None when there is none."""
    for comment_id, body in github.list_comments(pr):
        if Ledger.from_comment(body, project=project.id) is not None:
            return comment_id, body
    return None


def _restore_ledger(
    github: ReviewGitHub, project: Project, pr: int, before: tuple[int, str] | None
) -> None:
    """Put the ledger back as it was before the run.

    How: a ledger that existed is set back to its old text if it changed; a ledger the run
    created is deleted. Nothing else the run posted is touched: its summary and inline comments
    stay visible, but the findings record, which the gates and metrics read, is unchanged.
    """
    now = _ledger_comment(github, project, pr)
    if before is not None:
        if now is None or now[1] != before[1]:
            github.update_comment(before[0], before[1])
    elif now is not None:
        github.delete_comment(now[0])


def _put_back_labels(
    github: ReviewGitHub, pr: int, seen: int, agent_login: str, outcome: Outcome
) -> None:
    """Undo each label change the agent made after the first `seen` events.

    Why after the fact: GitHub gives a token that may comment the right to change labels too, so
    the review cannot be stopped from changing them; it can only have its changes undone. Changes
    by anyone else during the run, such as the owner adding a label, stay, and so do the labels
    harness-ledger manages itself (HARNESS_LABELS).

    How: newest first, a label the agent added is taken off and one it took off is added back.
    A failure here is added to the outcome as a warning, not raised, so it never hides the
    review's own result.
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
    """Replace the checkout's settings folders with the default branch's (BASE_SETTINGS).

    Why: the review runs in the PR's checkout, and Claude Code and the harness read their rules,
    caps and hooks from these folders. A person with write access could otherwise weaken their own
    PR's review or add a hook that runs with the tokens (owner decision 2026-12-15).

    How, for each folder:
    1. delete the PR's copy, tracked or not, so nothing of it is left;
    2. if ref has the folder (`git cat-file -e ref:folder`), check it out from ref; a folder the
       default branch lacks stays absent.
    ref is a commit-ish the checkout knows, such as origin/main. A git failure raises
    CalledProcessError, which stops the review before Claude.
    """
    for folder in BASE_SETTINGS:
        replace_folder_from(repo, ref, folder)


def place_from_env(environ: Mapping[str, str]) -> RunPlace:
    """Where this run is, from the workflow's environment.

    The link is built from GITHUB_SERVER_URL, GITHUB_REPOSITORY and GITHUB_RUN_ID, which Actions
    sets in every job. The transcript is kept only when VIDHI_REPO_PRIVATE is exactly "true"
    (the workflow passes github.event.repository.private); anything else counts as public, so a
    transcript is never kept by mistake. Who ran is the person who started the workflow.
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
