"""`harness-review`: the independent review on GitHub (spec 004, ADR 0005).

A project's caller file (project-template/.github/workflows/vidhi-review.yml) runs vidhi's
reusable review.yml on pull request events. That workflow calls this command four times:

    harness-review decide --pr N      whether this event starts a review, a fork note, or nothing
    harness-review settings           every secret and setting the review needs, by name
    harness-review fork-note --pr N   the one note a fork's PR gets instead of a review
    harness-review run --pr N         the review itself, through harness-step's run_step

Why a command and not workflow script: the rules (which events count, who may ask, what a
review that did not finish leaves behind) are tested here like the rest of the harness, and the
caller and the workflow hold no review logic (spec 004 AC16). Claude itself runs only inside
run_step, exactly as `harness-step review N` runs it on the owner's computer (AC8).
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from vidhi.adapters.claude_cli import ClaudeOutput, result_message, run_claude_process
from vidhi.adapters.github_rest import GitHubClient
from vidhi.config.env import approvers, trusted_accounts
from vidhi.config.env import generic_dir as find_generic_dir
from vidhi.core.github import GitHubError, LabelEvent, PullRequest, ReviewGitHub
from vidhi.core.ledger import Ledger
from vidhi.core.project import Project, ProjectConfigError, load_project
from vidhi.core.run_record import outcome_of, vidhi_version
from vidhi.services.doctor import check_project
from vidhi.services.owner_commands import DISPUTED, STUCK
from vidhi.services.run_step import RunPlace, run_step

# The label the owner adds to ask for another review (spec 004 AC1, AC4).
RE_REVIEW = "re-review"
# The repository variable that switches automatic review off (AC5).
AUTO_VARIABLE = "VIDHI_AUTO_REVIEW"
OFF = frozenset({"off", "false"})
ON = frozenset({"", "on", "true"})
# The pull request events that start a review (AC1). "labeled" counts only for RE_REVIEW.
STARTING_ACTIONS = frozenset({"opened", "ready_for_review", "labeled"})
PR_EVENTS = frozenset({"pull_request", "pull_request_target"})
# What the review needs, as the workflow hands it over (AC14): (kind, name) in the order named.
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
# What Claude Code says when the subscription token is refused. Inferred from Claude Code's
# messages for a bad or expired login ("Invalid API key · Please run /login", "OAuth token has
# expired", "API Error: 401 ... authentication_error"); not a documented contract (ADR 0005).
CLAUDE_REFUSED = re.compile(
    r"invalid api key|oauth token|authentication_error|failed to authenticate|run /login|\b401\b",
    re.IGNORECASE,
)
# Labels harness-ledger itself sets and clears under its own rules, with the same App token as the
# review (spec 002 AC18, AC21; spec 006 AC12). They are the harness's changes, not the reviewer's,
# so they are never put back.
HARNESS_LABELS = frozenset({DISPUTED, STUCK})
# The settings folders a review takes from the default branch, never from the PR (owner decision
# 2026-12-15, PR 43): the PR's own copies could loosen its review or add a Claude Code hook that
# runs with the review's tokens.
BASE_SETTINGS = (".harness", ".claude")
# The time limit of one review, in minutes, when the workflow sets none (AC12).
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


def decide(
    event_name: str,
    event: Mapping[str, Any],
    pr: PullRequest,
    *,
    repository: str,
    auto_review: str,
) -> Decision:
    """Whether this event starts a review of pr (spec 004 AC1, AC2, AC5, AC6, AC7).

    Why: the caller's triggers are broad (every label, every opened PR), so the rules that pick
    the events that count live here, where they are tested.

    How:
    1. a review asked for by hand (workflow_dispatch) always counts, even with automatic review
       off (AC5);
    2. a pull request event counts only for opened, ready_for_review, or the re-review label;
       the label counts only when a person added it, never a bot such as the agent App (AC7);
       automatic review switched off stops all of these (AC5), and a value that is neither on
       nor off stops them too, saying what to set, so a typo cannot spend the subscription;
    3. any other event counts for nothing;
    4. then the PR itself: closed or merged, or a draft for an automatic start, starts nothing
       (AC1); a head branch outside this repository (a fork, or a deleted fork) gets the fork
       note instead of a review (AC6).
    Nothing here looks at who wrote the PR, so a person's PR is reviewed like the team's (AC2).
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
    if pr.state != "open":
        return Decision("skip", f"PR {pr.number} is {'merged' if pr.merged else 'closed'}.")
    if pr.draft and not by_hand:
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
    """Each secret or setting the review needs that is missing or unusable, named by kind and
    name only, never by value (spec 004 AC14).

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
    """Leave the fork note on pr once; True when it was posted now (spec 004 AC6).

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

    Why: run_step only needs the output, but the review on GitHub must also know whether the run
    was stopped at its time limit (AC12) and what Claude said when it failed (AC15).
    runner is run_claude_process in real use and a stand-in in tests.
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
    *,
    project: Project,
    github: ReviewGitHub,
    claude: TimedClaude,
    trusted: frozenset[str],
    approvers: frozenset[str],
    agent_login: str,
    generic_dir: Path | None,
    repo: Path,
    place: RunPlace,
    plugin_dir: Path | None,
    problems: list[str],
) -> int:
    """Run one review of pr on GitHub and clean up after it; returns the exit code.

    problems are harness-doctor's findings for the checked-out project (AC9): any of them refuses
    the review. agent_login is the agent App's bot login, whose label changes are put back.

    How:
    1. refuse, with a note and no Claude work, when the PR is no longer open or the project's
       harness versions disagree (AC9, AC13);
    2. take the re-review label off, so the owner can add it again (AC4);
    3. remember the ledger comment and how many label changes the PR has had;
    4. run the review step through run_step, exactly as harness-step does (AC8), with the
       plugin folder, the place (for the run record and transcript, AC17, AC18) and the limit;
    5. if the run did not finish (time limit, turn cap, Claude refused, no result), put the
       ledger back as it was, so it records no findings from this run (AC12, AC15), and say why:
       a note on the PR for the time limit and turn cap, a named message for a refused token;
    6. a GitHub refusal of the team's token is named as such (AC15);
    7. always, put back label changes the agent made during the run (AC11).
    """
    try:
        state = github.pull_request(pr)
        if state.state != "open":
            word = "merged" if state.merged else "closed"
            _note(github, pr, "refused", f"The review did not start: PR {pr} is {word}.")
            return 1
        if problems:
            lines = "\n".join(f"- {problem}" for problem in problems)
            _note(
                github,
                pr,
                "refused",
                "The review did not start: the project's harness setup has problems "
                f"(harness-doctor):\n\n{lines}",
            )
            return 1
        if RE_REVIEW in state.labels:
            github.remove_label(pr, RE_REVIEW)
        ledger = _ledger_comment(github, project, pr)
        seen = len(github.label_events(pr))
    except GitHubError as error:
        return _github_refused(error)
    try:
        code = run_step(
            "review",
            pr,
            project=project,
            github=github,
            claude=claude,
            trusted=trusted,
            approvers=approvers,
            generic_dir=generic_dir,
            repo=repo,
            plugin_dir=plugin_dir,
            place=place,
        )
        unfinished = _unfinished(claude.last)
        if unfinished is not None:
            _restore_ledger(github, project, pr, ledger)
            if unfinished.note:
                _note(github, pr, "unfinished", unfinished.note)
            print(unfinished.message, file=sys.stderr)
            code = 1
        return code
    except GitHubError as error:
        return _github_refused(error)
    finally:
        _put_back_labels(github, pr, seen, agent_login)


@dataclass(frozen=True)
class _Unfinished:
    """Why a run did not finish: the message for the run's log, and the note for the PR ("" for
    none)."""

    message: str
    note: str


def _unfinished(output: ClaudeOutput | None) -> _Unfinished | None:
    """Why the review did not finish, or None if it finished (or never ran, when run_step
    refused before Claude and said why itself).

    How: a run stopped at the time limit, or one whose result says the turn cap was reached,
    gets a note naming that and how to ask again (AC12). Error text or an error result that
    matches CLAUDE_REFUSED is a refused subscription token (AC15). Any other run without a clean
    result is an error, named in the log.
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


def _github_refused(error: GitHubError) -> int:
    """Name a GitHub refusal of the team's token (AC15), or report another GitHub failure."""
    if error.status in (401, 403):
        print(
            f"GitHub refused the team's access (the agent App's token): {error}. Check the "
            "VIDHI_AGENT_APP_ID variable, the VIDHI_AGENT_KEY secret and that the App is "
            "installed on this repository.",
            file=sys.stderr,
        )
    else:
        print(f"GitHub failed during the review: {error}", file=sys.stderr)
    return 1


def _note(github: ReviewGitHub, pr: int, kind: str, text: str) -> None:
    """Post one of the review's notes, with its marker, and print it for the run's log."""
    print(text, file=sys.stderr)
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
    """Put the ledger back as it was before the run (AC12, AC15).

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


def _put_back_labels(github: ReviewGitHub, pr: int, seen: int, agent_login: str) -> None:
    """Undo each label change the agent made after the first `seen` events (AC11).

    Why after the fact: GitHub gives a token that may comment the right to change labels too, so
    the review cannot be stopped from changing them; it can only have its changes undone. Changes
    by anyone else during the run, such as the owner adding a label, stay, and so do the labels
    harness-ledger manages itself (HARNESS_LABELS).

    How: newest first, a label the agent added is taken off and one it took off is added back.
    A failure here is reported, not raised, so it never hides the review's own result.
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
            print(f"Put back {len(changes)} label change(s) the review made.", file=sys.stderr)
    except GitHubError as error:
        print(f"Could not check the labels after the review: {error}", file=sys.stderr)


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
        target = repo / folder
        if target.is_dir() and not target.is_symlink():
            shutil.rmtree(target)
        elif target.exists() or target.is_symlink():
            target.unlink()
        exists = subprocess.run(  # noqa: S603 (fixed command, ref and folder as arguments)
            ["git", "-C", str(repo), "cat-file", "-e", f"{ref}:{folder}"],  # noqa: S607
            capture_output=True,
            check=False,
        )
        if exists.returncode == 0:
            subprocess.run(  # noqa: S603
                ["git", "-C", str(repo), "checkout", ref, "--", folder],  # noqa: S607
                capture_output=True,
                check=True,
            )


def place_from_env(environ: Mapping[str, str]) -> RunPlace:
    """Where this run is, from the workflow's environment (AC17, AC18).

    The link is built from GITHUB_SERVER_URL, GITHUB_REPOSITORY and GITHUB_RUN_ID, which Actions
    sets in every job. The transcript is kept only when VIDHI_REPO_PRIVATE is exactly "true"
    (the workflow passes github.event.repository.private); anything else counts as public, so a
    transcript is never kept by mistake.
    """
    server = environ.get("GITHUB_SERVER_URL", "https://github.com")
    repository, run_id = environ.get("GITHUB_REPOSITORY", ""), environ.get("GITHUB_RUN_ID", "")
    url = f"{server}/{repository}/actions/runs/{run_id}" if repository and run_id else ""
    return RunPlace(
        ran_on="github",
        run_url=url,
        keep_transcript=environ.get("VIDHI_REPO_PRIVATE", "") == "true",
    )


def _client(token_names: tuple[str, ...]) -> GitHubClient:
    """A GitHub client for GITHUB_REPOSITORY with the first token set among token_names; exits 2
    naming them when none is."""
    token = next((os.environ[name] for name in token_names if os.environ.get(name)), "")
    repository = os.environ.get("GITHUB_REPOSITORY", "")
    if not token or not repository:
        print(f"Set GITHUB_REPOSITORY and one of {', '.join(token_names)}.", file=sys.stderr)
        sys.exit(2)
    return GitHubClient(token=token, repository=repository)


def _write_output(name: str, value: str) -> None:
    """Hand a value to later jobs through the file Actions names in GITHUB_OUTPUT (if any)."""
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as file:
            file.write(f"{name}={value}\n")


def _cmd_decide(pr: int) -> int:
    """`decide`: read the event, decide, and hand the action to the workflow as `action`."""
    with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as file:
        event = cast(dict[str, Any], json.load(file))
    github = _client(("GITHUB_TOKEN",))
    decision = decide(
        os.environ.get("GITHUB_EVENT_NAME", ""),
        event,
        github.pull_request(pr),
        repository=github.repository,
        auto_review=os.environ.get(AUTO_VARIABLE, ""),
    )
    print(decision.reason)
    _write_output("action", decision.action)
    return 1 if decision.owner_fix else 0


def _cmd_settings() -> int:
    """`settings`: name each missing secret or setting and fail, or say all are there."""
    missing = missing_settings(os.environ)
    if missing:
        print(
            f"The review cannot start. Missing: {', '.join(missing)}. See {GUIDE}.",
            file=sys.stderr,
        )
        return 1
    print("Every secret and setting the review needs is set.")
    return 0


def _cmd_fork_note(pr: int) -> int:
    """`fork-note`: post the fork note once, as the agent App."""
    github = _client(("GH_TOKEN", "VIDHI_AGENT_TOKEN"))
    trusted = frozenset({f"{os.environ.get('VIDHI_AGENT_SLUG', '')}[bot]"})
    posted = post_fork_note(github, pr, trusted=trusted)
    print("Fork note posted." if posted else "Fork note already on the PR.")
    return 0


def _cmd_run(pr: int) -> int:
    """`run`: the review itself, in the project's checkout, as the agent App.

    How: first put the default branch's settings folders in place of the PR's
    (use_default_branch_settings, from origin/<VIDHI_DEFAULT_BRANCH>); then load the project and
    the harness-doctor findings for it, then review_on_github with the plugin folder, the place
    and the time limit the workflow set. The workflow hands the
    approvers over as HARNESS_OWNER; a project whose settings name another variable gets them
    under that name too, so approvers() finds them.
    """
    rules_dir = find_generic_dir()
    root = Path.cwd()
    branch = os.environ.get("VIDHI_DEFAULT_BRANCH", "")
    if not branch:
        print("The review did not start: VIDHI_DEFAULT_BRANCH is not set.", file=sys.stderr)
        return 1
    try:
        use_default_branch_settings(root, f"origin/{branch}")
    except subprocess.CalledProcessError as error:
        print(f"The review did not start: git failed: {error}", file=sys.stderr)
        return 1
    problems = check_project(root, generic_dir=rules_dir, running_version=vidhi_version())
    try:
        project = load_project(root)
        os.environ.setdefault(project.owner_variable, os.environ.get("HARNESS_OWNER", ""))
        slug = os.environ.get("VIDHI_AGENT_SLUG", "")
        minutes = float(os.environ.get("VIDHI_STEP_TIMEOUT_MIN") or DEFAULT_MINUTES)
        plugin = os.environ.get("VIDHI_PLUGIN_DIR", "")
        return review_on_github(
            pr,
            project=project,
            github=_client(("GH_TOKEN", "VIDHI_AGENT_TOKEN")),
            claude=TimedClaude(minutes * 60),
            trusted=trusted_accounts(project),
            approvers=approvers(project),
            agent_login=f"{slug}[bot]",
            generic_dir=rules_dir,
            repo=root,
            place=place_from_env(os.environ),
            plugin_dir=Path(plugin) if plugin else None,
            problems=problems,
        )
    except (ProjectConfigError, ValueError) as error:
        print(f"The review did not start: {error}", file=sys.stderr)
        return 1


def main() -> None:
    """Console entry point `harness-review decide|settings|fork-note|run [--pr N]`, run by the
    reusable review workflow. Exit 0 ok, 1 refused or failed, 2 usage."""
    parser = argparse.ArgumentParser(prog="harness-review")
    parser.add_argument("command", choices=["decide", "settings", "fork-note", "run"])
    parser.add_argument("--pr", type=int)
    args = parser.parse_args()
    if args.command == "settings":
        sys.exit(_cmd_settings())
    if args.pr is None:
        parser.error(f"{args.command} needs --pr")
    commands = {"decide": _cmd_decide, "fork-note": _cmd_fork_note, "run": _cmd_run}
    try:
        sys.exit(commands[args.command](args.pr))
    except GitHubError as error:
        sys.exit(_github_refused(error))
