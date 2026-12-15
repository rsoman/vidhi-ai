"""harness-step: run one step with its role and post a run record (spec 002 AC31, C42).

    uv run harness-step <step> <pr>

Runs `claude -p "/vidhi:<step> <pr>" --output-format json` with HARNESS_ROLE set for the step's
role, the project's model and the step's turn cap, in a minimal environment (see minimal_env),
then posts one run record built from Claude's result message. If there is no result message,
nothing is posted and the command fails.
"""

import os
import sys
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import httpx

from vidhi.adapters.app_token import AppTokenError, mint_agent_token
from vidhi.adapters.claude_cli import (
    Claude,
    claude_command,
    minimal_env,
    result_message,
    run_claude,
)
from vidhi.adapters.transcripts import provider_of, save_transcript, transcripts_folder
from vidhi.config.env import approvers, trusted_accounts
from vidhi.config.wiring import MissingTokenError, client_for
from vidhi.core.constants import AGENT_SLUG_VARIABLE, AGENT_TOKEN_VARIABLE
from vidhi.core.github import Comment, GitHub, GitHubError
from vidhi.core.ledger import Ledger
from vidhi.core.owner import is_approver_comment, not_approver_reason
from vidhi.core.project import Project, ProjectConfigError, load_project
from vidhi.core.rules import generic_dir as find_generic_dir
from vidhi.core.run_record import (
    RunDetails,
    Usage,
    format_record,
    harness_hash,
    outcome_of,
    read_run_records,
    step_rules_hash,
)
from vidhi.core.steps import FREEZE_STEPS, ISSUE_STEPS, MAX_FIX_ROUNDS, STEP_ROLES
from vidhi.services.owner_commands import apply_owner_commands, load_ledger
from vidhi.services.red_check import red_check

# The run record's transcript pointer when a run on GitHub keeps none: the repository is public,
# and GitHub lets every signed-in user download a public repository's run files (spec 004 AC18).
NOT_KEPT_PUBLIC = "not-kept:public-repository"


@dataclass(frozen=True)
class RunPlace:
    """Where a step runs, for its run record and its transcript (spec 004 AC17, AC18).

    ran_on is "local" (the owner's computer, the default) or "github"; run_url links the
    Actions run. keep_transcript is False for a run on GitHub in a public repository: no
    transcript is written, and the record says why (NOT_KEPT_PUBLIC).
    """

    ran_on: str = "local"
    run_url: str = ""
    keep_transcript: bool = True


LOCAL = RunPlace()


def run_step(
    step: str,
    pr: int,
    *,
    project: Project,
    github: GitHub,
    claude: Claude,
    trusted: frozenset[str],
    approvers: frozenset[str] = frozenset(),
    generic_dir: Path | None = None,
    repo: Path | None = None,
    plugin_dir: Path | None = None,
    place: RunPlace = LOCAL,
) -> int:
    """Run one step with its role and post its run record; returns the exit code.

    approvers are the logins that may pass a gate (see approvers()); none, the default, means no
    gate passes (spec 001 AC14). repo is the checkout the step ran in; with it, a tests step is
    followed by the red check (spec 002 AC10). plugin_dir loads the vidhi plugin from a folder
    (`--plugin-dir`), as on a GitHub runner where nothing is installed; on the owner's computer it
    is None and the installed plugin loads. place says where the run is, for the run record and
    the transcript (RunPlace, spec 004 AC17, AC18).

    How:
    1. find the step's role, and its round from the trusted run records already on the PR;
    2. on a PR, apply the owner's waiting `block R3`, `/uphold` and `/dismiss` commands
       (apply_owner_commands), then check the gates (_gate_refusal): a step that may not start
       yet prints why and stops before Claude runs (spec 002 AC8, AC12, AC24; spec 006 AC6);
    3. for a fix past the round cap, continue only if an approver asked with /fix, one round per
       /fix; otherwise label the PR ai:stuck, say what the owner can do, and stop (AC21);
    4. run `claude -p "/vidhi:<step> <pr>"` in a minimal environment with HARNESS_ROLE set, the
       project's model and the step's cap;
    5. a clean test review with no open blocking test findings records the head as the freeze point;
    6. post the run record. No result message from Claude means nothing is posted and the run fails;
    7. after a clean tests step, run the red check in repo (_red_check); a bad red fails the step.
    """
    role = STEP_ROLES.get(step)
    if role is None:
        print(f"Unknown step '{step}'. Steps: {', '.join(sorted(STEP_ROLES))}", file=sys.stderr)
        return 2
    comments = github.comments(pr)
    earlier = read_run_records(comments, project=project.id, trusted=trusted)
    round_number = 1 + sum(1 for record in earlier if record.fields["step"] == step)
    head = "" if step in ISSUE_STEPS else github.pull_request(pr).head_sha
    # On a PR, the owner's `block R3` and ruling comments first, so the gates below see the
    # findings they changed (spec 002 AC42, spec 006 AC6). A ledger that cannot be read or saved
    # stops the step (spec 006 AC13).
    commands_failed = step not in ISSUE_STEPS and apply_owner_commands(
        github, project, pr=pr, approvers=approvers, trusted=trusted
    )
    if commands_failed:
        return 1
    refusal = _gate_refusal(step, github, project, pr, comments, approvers=approvers)
    if refusal:
        print(refusal, file=sys.stderr)
        return 1
    if step == "fix" and round_number > MAX_FIX_ROUNDS:
        # approvers() never holds a bot login, so only a person's own /fix counts.
        owner_fixes = sum(
            1 for c in comments if is_approver_comment(c, approvers) and c.body.strip() == "/fix"
        )
        if round_number - MAX_FIX_ROUNDS > owner_fixes:
            github.add_labels(pr, ["ai:stuck"])
            github.create_comment(
                pr,
                f"Loop stopped after {MAX_FIX_ROUNDS} fix rounds. Owner: `/fix` for one more "
                "round, take the PR over, or close it.",
            )
            print("Fix round cap reached; waiting for the owner's /fix.", file=sys.stderr)
            return 1

    # Plugin skills are namespaced by the plugin's name, so the step's skill is /vidhi:<step>.
    prompt = f"/vidhi:{step} {pr}"
    command = claude_command(
        prompt, model=project.model, max_turns=project.caps.get(step), plugin_dir=plugin_dir
    )
    # Two empty folders, removed after the run: the GitHub CLI's config, so the agent cannot use
    # a stored sign-in, and the run's own home (see minimal_env).
    with tempfile.TemporaryDirectory(prefix="vidhi-run-") as scratch:
        gh_config, home = Path(scratch) / "gh", Path(scratch) / "home"
        gh_config.mkdir()
        home.mkdir()
        env = minimal_env(
            with_agent_token(dict(os.environ), project),
            role=role,
            gh_config=gh_config,
            keep=(project.owner_variable,),
            home=home,
        )
        started = _utc_now()
        output = claude(command, env)
        ended = _utc_now()
    known = tuple(env[name] for name in ("GH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN") if name in env)
    # The file name says which run it is; no ":" in the time, which Windows does not allow.
    name = f"{project.id}-pr{pr}-{step}-r{round_number}-{started.replace(':', '')}.jsonl"
    transcript = _keep_transcript(place, name, output, known)
    result = result_message(output)
    if result is None:
        print("Claude produced no result message; no run record posted.", file=sys.stderr)
        return 1

    models = tuple(cast(dict[str, Any], result.get("modelUsage") or {}))
    details = RunDetails(
        provider=provider_of(models),
        models=models,
        command=tuple(command),
        prompt=prompt,
        started=started,
        ended=ended,
        transcript=transcript,
        ran_on=place.ran_on,
        run_url=place.run_url,
    )
    freeze = None
    if step in FREEZE_STEPS and outcome_of(result) == "ok":
        # Any open blocking test finding keeps the tests unfrozen.
        freeze = None if _open_blocking_tests(github, project, pr) else head
    record = format_record(
        project,
        role=role,
        step=step,
        round_number=round_number,
        harness=harness_hash(project, step=step, generic_dir=generic_dir),
        rules=step_rules_hash(project, role=role, generic_dir=generic_dir),
        head=head,
        usage=Usage.from_result(result),
        outcome=outcome_of(result),
        freeze=freeze,
        details=details,
    )
    github.create_comment(pr, record)
    if outcome_of(result) != "ok":
        return 1
    if step == "tests" and repo is not None:
        return _red_check(github, project, pr, repo)
    return 0


def _keep_transcript(place: RunPlace, name: str, output: str, known: tuple[str, ...]) -> str:
    """Save the run's masked transcript where the place allows, and return the record's pointer.

    Why here, before the result is read: a run that crashed still leaves its transcript.

    How:
    1. a place that keeps no transcript (a public repository on GitHub) writes nothing and
       returns NOT_KEPT_PUBLIC, so the record says so (spec 004 AC18);
    2. otherwise save it (save_transcript masks it); on GitHub the workflow uploads the folder
       with the run, so the pointer says "artifact:<file>" instead of "local:<file>".
    """
    if not place.keep_transcript:
        return NOT_KEPT_PUBLIC
    pointer = save_transcript(transcripts_folder(), name, output, known=known)
    if place.ran_on == "github" and pointer.startswith("local:"):
        return "artifact:" + pointer.removeprefix("local:")
    return pointer


def _red_check(github: GitHub, project: Project, pr: int, repo: Path) -> int:
    """Fail the step when a new test fails for the wrong reason (spec 002 AC10), before anyone
    reviews the tests.

    How: run the red check from the PR's base commit to the checkout's HEAD; on problems, post
    them on the PR (so the engineer's next run and the owner see them), print them and return 1.
    """
    result = red_check(repo, project, base=github.pull_request(pr).base_sha)
    if result.passed:
        return 0
    lines = "\n".join(f"- {problem}" for problem in result.problems)
    github.create_comment(pr, f"Red check failed. Fix these before `/review-tests`:\n\n{lines}")
    print(f"Red check failed:\n{lines}", file=sys.stderr)
    return 1


def _gate_refusal(
    step: str,
    github: GitHub,
    project: Project,
    pr: int,
    comments: list[Comment],
    *,
    approvers: frozenset[str],
) -> str | None:
    """Why the step may not start yet, or None if it may (spec 002 AC8, AC12, AC24).

    Why here: harness-step checks before Claude runs, so no agent can skip a gate, and the same
    check holds on the owner's machine and in Actions.

    How:
    1. tests: needs an approver's /approve-spec. With no approver named, refuse and name the
       variable to set (spec 001 AC14). Otherwise look for comments whose first line is exactly
       /approve-spec; one an approver wrote themselves passes (vidhi.core.owner: their login and no
       Claude footer). Every other approval, the agent App's or one Claude posted under an
       approver's login, is listed in the refusal as ignored with the reason, so the owner sees why
       (AC24, spec 001 AC13);
    2. implement: refused while the ledger has an open blocking test finding (T...), naming them
       (AC12);
    3. fix: refused while any finding is disputed, naming them, so the owner can rule in as
       many comments as they like and pay for one round (spec 006 AC15). The waiting rulings were
       applied just before this check (run_step step 2);
    4. every other step has no gate here.
    """
    if step == "tests":
        if not approvers:
            return (
                f"No approver is named, so no gate can pass. Set {project.owner_variable} to the "
                "approvers' GitHub logins, separated by commas."
            )
        approvals = [c for c in comments if _is_command(c.body, "/approve-spec")]
        if not any(is_approver_comment(c, approvers) for c in approvals):
            ignored = "".join(
                f" (ignored /approve-spec from {c.author}: {not_approver_reason(c)})"
                for c in approvals
            )
            return f"Waiting for an approver's /approve-spec on PR {pr}.{ignored}"
    if step == "implement":
        open_ids = _open_blocking_tests(github, project, pr)
        if open_ids:
            return f"Blocking test findings still open: {', '.join(open_ids)}. Triage them first."
    if step == "fix":
        disputed = load_ledger(github, project, pr).disputed_ids()
        if disputed:
            return (
                f"Disputes still open on PR {pr}: {', '.join(disputed)}. The fix round waits until "
                "an approver rules on each (/uphold <id> or /dismiss <id>), so every upheld "
                "finding is fixed in one round."
            )
    return None


def _is_command(body: str, command: str) -> bool:
    """Whether the comment's first line is exactly this command, spaces around it aside.

    Why the whole first line: "I will /approve-spec tomorrow" must not pass a gate, and a command
    followed by a note on later lines still counts.
    """
    lines = body.strip().splitlines()
    return bool(lines) and lines[0].strip() == command


def _utc_now() -> str:
    """The time now in UTC, to the second, as 2026-12-07T13:20:00Z."""
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _open_blocking_tests(github: GitHub, project: Project, pr: int) -> list[str]:
    """The ids of the ledger's open blocking test findings (T...), in ledger order.

    Why: any of them blocks the freeze point (spec 002 AC12) and the implement gate, which names
    them. Only this project's ledger comment counts; no ledger means none.
    """
    for _, body in github.list_comments(pr):
        ledger = Ledger.from_comment(body, project=project.id)
        if ledger is not None:
            return [
                f.id
                for f in ledger.findings
                if f.id.startswith("T")
                and f.blocking
                and f.status not in ("resolved", "dismissed", "deferred")
            ]
    return []


def with_agent_token(
    source: dict[str, str],
    project: Project,
    *,
    transport: httpx.BaseTransport | None = None,
    now: float | None = None,
) -> dict[str, str]:
    """source with the agent App's token added, when the owner's machine can mint one.

    Why: on the owner's machine nothing else gives the team run its own GitHub identity; without
    it a local run could not post or push at all (ADR 0001 section 6, spec 001 AC26).

    How: mint_agent_token returns VIDHI_AGENT_TOKEN and the App's slug, or None (Actions already
    set the token, or no key file is set). The token is added; the slug only when the owner set
    none, since an explicit VIDHI_AGENT_SLUG is the owner's choice. minimal_env then passes the
    token on as GH_TOKEN and leaves the key's variables out. transport and now are for tests.
    """
    minted = mint_agent_token(source, project.repository, transport=transport, now=now)
    if minted is None:
        return source
    added = dict(source)
    added[AGENT_TOKEN_VARIABLE] = minted[AGENT_TOKEN_VARIABLE]
    added.setdefault(AGENT_SLUG_VARIABLE, minted[AGENT_SLUG_VARIABLE])
    return added


def main() -> None:
    """Console entry point `harness-step <step> <pr>`. Exit 0 ok, 1 failed or stopped, 2 usage."""
    if len(sys.argv) != 3 or not sys.argv[2].isdigit():
        print("Usage: harness-step <step> <pr>", file=sys.stderr)
        sys.exit(2)
    rules_dir = find_generic_dir()
    if rules_dir is None:
        # Without them the agent would run without its rules and the record could not name them.
        print(
            "Cannot find the generic rules: set CLAUDE_PLUGIN_ROOT or VIDHI_RULES_DIR.",
            file=sys.stderr,
        )
        sys.exit(2)
    try:
        project = load_project(Path.cwd())
        try:
            github = client_for(project)
        except MissingTokenError as error:
            print(error, file=sys.stderr)
            sys.exit(2)
        code = run_step(
            sys.argv[1],
            int(sys.argv[2]),
            project=project,
            github=github,
            claude=run_claude,
            trusted=trusted_accounts(project),
            approvers=approvers(project),
            generic_dir=rules_dir,
            repo=Path.cwd(),
        )
    except (ProjectConfigError, GitHubError, AppTokenError, ValueError) as error:
        print(error, file=sys.stderr)
        code = 1
    sys.exit(code)
