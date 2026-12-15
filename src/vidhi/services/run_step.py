"""harness-step: run one step with its role and post a run record (spec 002 AC31, C42).

    uv run harness-step <step> <pr>

Runs `claude -p "/vidhi:<step> <pr>" --output-format json` with HARNESS_ROLE set for the step's
role, the project's model and the step's turn cap, in a minimal environment (see minimal_env),
then posts one run record built from Claude's result message. If there is no result message,
nothing is posted and the command fails.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import httpx

from vidhi.adapters.app_token import AppTokenError, mint_agent_token
from vidhi.adapters.github_rest import Comment, GitHub, GitHubClient, GitHubError
from vidhi.adapters.transcripts import provider_of, save_transcript, transcripts_folder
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
from vidhi.core.secret_scan import mask
from vidhi.services.owner_commands import apply_owner_commands, load_ledger
from vidhi.services.red_check import red_check

Claude = Callable[[list[str], dict[str, str]], str]

STEP_ROLES = {
    "issue": "product-owner",
    "spec": "product-owner",
    "design": "designer",
    "tests": "engineer",
    "review-tests": "lead-engineer",
    "implement": "engineer",
    "review": "lead-engineer",
    "qa": "qa",
    "triage": "engineer",
    "fix": "engineer",
    "bug": "lead-engineer",
    "bug-check": "lead-engineer",
    "walkthrough": "engineer",
}
# Steps whose clean run sets the test freeze point (plan check C51, C62).
FREEZE_STEPS = {"review-tests", "bug-check"}
# Steps that run on an issue, not a PR.
ISSUE_STEPS = {"issue", "spec", "bug"}
# GitHub's own login for workflow jobs that post with GITHUB_TOKEN (for example walkthrough.yml).
ACTIONS_BOT = "github-actions[bot]"
# The agent App's slug, set by the workflow from create-github-app-token's app-slug output, or on
# the owner's machine. Its bot login is "<slug>[bot]"; the App's name is each project's choice.
AGENT_SLUG_VARIABLE = "VIDHI_AGENT_SLUG"
# App slugs are lower-case letters, digits and hyphens, starting with a letter or digit.
SLUG = re.compile(r"[a-z0-9][a-z0-9-]*")
# The only names a project's settings may pass into a team run through `keep`: a variable named
# as an owner login (HARNESS_OWNER by default). An allowlist, because a list of names that hold a
# sign-in (tokens, APPDATA, SSH_AUTH_SOCK...) can never be complete (spec 001 AC26).
KEEPABLE = re.compile(r"[A-Z][A-Z0-9_]*OWNER")
# The only variables a team run inherits (spec 001 AC26, ADR 0003): what a program needs
# to start on Linux, macOS and Windows (path, home, temp, locale), nothing that holds a secret.
# APPDATA is left out on purpose: the GitHub CLI keeps the owner's sign-in there on Windows.
BASICS = (
    "PATH",
    "HOME",
    "USER",
    "SHELL",
    "TMP",
    "TEMP",
    "TMPDIR",
    "LANG",
    "LC_ALL",
    # Windows: the user's home, and what a program needs to find and start other programs.
    "USERPROFILE",
    "SYSTEMROOT",
    "WINDIR",
    "COMSPEC",
    "PATHEXT",
)
# The agent's own GitHub token: the agent App's installation token, never the owner's sign-in.
# Actions sets it from create-github-app-token; on the owner's machine harness-step mints it from
# the App key (with_agent_token, vidhi.adapters.app_token). Without either, a team run has no GitHub token.
AGENT_TOKEN_VARIABLE = "VIDHI_AGENT_TOKEN"  # noqa: S105 (a variable name, not a token)
# The one git credential helper a team run has (with home set): a shell function that answers
# git's "get" with the agent App's token from $GH_TOKEN at the moment git asks, so the token is
# never written into any git setting. x-access-token is the user name GitHub expects with an App
# installation token.
# S105 (suppressed) takes "password=" for a hard-coded password; the helper holds no secret.
TOKEN_HELPER = (
    '!f() { test "$1" = get && echo username=x-access-token && echo "password=$GH_TOKEN"; }; f'  # noqa: S105
)
# After this many fix rounds the loop stops; each further round needs the owner's /fix (AC21).
MAX_FIX_ROUNDS = 2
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


@dataclass(frozen=True)
class ClaudeOutput:
    """What one Claude Code process left behind: its output (the transcript, one JSON message per
    line), its error text, and whether it was stopped at its time limit (spec 004 AC12)."""

    stdout: str
    stderr: str = ""
    timed_out: bool = False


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

    # Plugin skills are namespaced by the plugin's name (ADR 0001 section 1).
    prompt = f"/vidhi:{step} {pr}"
    # stream-json with --verbose prints every message of the run, one JSON object per line: the
    # transcript (AC44). The result message is still among them (see _result).
    command = [
        "claude",
        "-p",
        prompt,
        "--output-format",
        "stream-json",
        "--verbose",
        "--model",
        project.model,
    ]
    if step in project.caps:
        command += ["--max-turns", str(project.caps[step])]
    if plugin_dir is not None:
        command += ["--plugin-dir", str(plugin_dir)]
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


def result_message(stdout: str) -> dict[str, Any] | None:
    """Claude Code's result message from its output, or None if there is none.

    How: the output is one JSON message per line (stream-json). Lines that are not JSON objects
    are skipped; the last message whose type is "result" wins, because a later turn (for example
    after a background task) can follow an earlier result. A single JSON document, as the json
    output format prints, is one line and reads the same way.
    """
    found: dict[str, Any] | None = None
    for line in stdout.splitlines():
        try:
            data: Any = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and cast(dict[str, Any], data).get("type") == "result":
            found = cast(dict[str, Any], data)
    return found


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


def minimal_env(
    source: dict[str, str],
    *,
    role: str,
    gh_config: Path,
    keep: tuple[str, ...] = (),
    home: Path | None = None,
) -> dict[str, str]:
    """The whole environment a team run gets, built from source (normally os.environ).

    Why: an agent can print its environment, so anything in it could leak, and a stored sign-in on
    the machine would let it act as the owner. The run gets the basics, the agent App's
    short-lived token as GH_TOKEN, the Claude token, its role, and the two names that say whom to
    trust (the agent App's slug and the owner's login). Never the owner's GITHUB_TOKEN, the agent
    App's key (VIDHI_AGENT_KEY, VIDHI_AGENT_KEY_FILE) or any other variable of the owner's (spec
    001 AC26). Commands inside the run that try to undo this are blocked best effort by
    vidhi.core.guard (SIGN_IN_CHANGE); this is a strong default on a person's machine, not a sandbox.

    How:
    1. copy only the BASICS that exist;
    2. pass VIDHI_AGENT_TOKEN on as GH_TOKEN (the name the gh CLI reads), and nothing else as it;
    3. copy CLAUDE_CODE_OAUTH_TOKEN if present;
    4. point the GitHub CLI at gh_config, an empty folder, and switch off git's credential helpers
       through GIT_CONFIG_COUNT (an empty credential.helper resets the list), so neither gh's
       stored sign-in nor a credential helper is used;
    5. copy the agent App's slug and the names in keep (the variable that holds the owner's
       login), so harness-ledger inside the run knows whose comments to trust; a keep name that
       is not an owner name (KEEPABLE) raises ValueError instead of being copied;
    6. set HARNESS_ROLE from the step, overwriting any value left in the person's environment
       (spec 001 AC30);
    7. with home (harness-step always gives one, port 6), the run gets that empty folder as HOME
       and USERPROFILE, so git cannot use the owner's SSH keys or .netrc (_own_home).
    """
    env = {name: source[name] for name in BASICS if name in source}
    if AGENT_TOKEN_VARIABLE in source:
        env["GH_TOKEN"] = source[AGENT_TOKEN_VARIABLE]
    if "CLAUDE_CODE_OAUTH_TOKEN" in source:
        env["CLAUDE_CODE_OAUTH_TOKEN"] = source["CLAUDE_CODE_OAUTH_TOKEN"]
    env["GH_CONFIG_DIR"] = str(gh_config)
    env["GIT_CONFIG_COUNT"] = "1"
    env["GIT_CONFIG_KEY_0"] = "credential.helper"
    env["GIT_CONFIG_VALUE_0"] = ""
    for name in keep:
        if not KEEPABLE.fullmatch(name):
            raise ValueError(f"{name} may hold a sign-in; a team run only inherits *_OWNER names.")
    for name in (AGENT_SLUG_VARIABLE, *keep):
        if name in source:
            env[name] = source[name]
    env["HARNESS_ROLE"] = role
    if home is not None:
        _own_home(env, source, home)
    return env


def _own_home(env: dict[str, str], source: dict[str, str], home: Path) -> None:
    """Give the run its own empty home folder, and name what it still needs from the owner's.

    Why: the owner's home holds SSH keys, .netrc and other sign-ins that git and other tools
    would use silently (spec 001 AC26, the known limit carried from port 4).

    How, changing env in place:
    1. HOME and USERPROFILE (Windows) become home;
    2. CLAUDE_CONFIG_DIR stays the owner's Claude Code folder (as set, else ~/.claude under the
       owner's HOME, or USERPROFILE on Windows), where the vidhi plugin and its settings are; the
       Claude token is passed anyway, so this opens nothing new;
    3. git's identity comes from the agent App's slug (<slug>[bot]), since there is no global
       git config any more; without a slug git asks the repository's own config;
    4. git settings through GIT_CONFIG_COUNT, after the reset of stored helpers (index 0): one
       credential helper that reads $GH_TOKEN when asked (TOKEN_HELPER), and SSH addresses of
       github.com rewritten to HTTPS, because the run has no SSH keys.
    """
    owner_home = source.get("HOME") or source.get("USERPROFILE") or ""
    env["HOME"] = str(home)
    env["USERPROFILE"] = str(home)
    claude_dir = source.get("CLAUDE_CONFIG_DIR") or (
        str(Path(owner_home) / ".claude") if owner_home else ""
    )
    if claude_dir:
        env["CLAUDE_CONFIG_DIR"] = claude_dir
    slug = source.get(AGENT_SLUG_VARIABLE, "")
    if slug:
        name = f"{slug}[bot]"
        for role in ("AUTHOR", "COMMITTER"):
            env[f"GIT_{role}_NAME"] = name
            env[f"GIT_{role}_EMAIL"] = f"{name}@users.noreply.github.com"
    extra = [
        ("credential.helper", TOKEN_HELPER),
        ("url.https://github.com/.insteadOf", "git@github.com:"),
        ("url.https://github.com/.insteadOf", "ssh://git@github.com/"),
    ]
    first = int(env["GIT_CONFIG_COUNT"])
    for offset, (key, value) in enumerate(extra):
        env[f"GIT_CONFIG_KEY_{first + offset}"] = key
        env[f"GIT_CONFIG_VALUE_{first + offset}"] = value
    env["GIT_CONFIG_COUNT"] = str(first + len(extra))


def run_claude_process(
    command: list[str], env: dict[str, str], *, timeout_s: float | None = None
) -> ClaudeOutput:
    """Run the Claude Code command with exactly env (see minimal_env) and return what it left.

    timeout_s stops the process after that many seconds (the review on GitHub, spec 004 AC12);
    None waits for it to end. Its error text is printed with the run's own tokens masked, and is
    also returned, so a caller can tell why it failed (spec 004 AC15).

    How:
    1. run it without a shell, capturing both outputs as text;
    2. a missing `claude` program gives empty output and a message, so harness-step reports
       "no result message" instead of a traceback;
    3. past timeout_s, subprocess kills the process; whatever it printed so far is kept (Python
       gives it as bytes or text depending on the platform, so both are read);
    4. print the masked error text, and return the three parts.
    """
    timed_out = False
    try:
        completed = subprocess.run(  # noqa: S603 (fixed command, no shell)
            command, env=env, capture_output=True, text=True, check=False, timeout=timeout_s
        )
        stdout, stderr = completed.stdout, completed.stderr
    except FileNotFoundError:
        print("Claude Code (`claude`) is not on PATH.", file=sys.stderr)
        return ClaudeOutput(stdout="", stderr="")
    except subprocess.TimeoutExpired as stopped:
        timed_out = True
        stdout, stderr = _text(stopped.stdout), _text(stopped.stderr)
    if stderr:
        # The run's own tokens are masked by value too, whatever their shape.
        known = tuple(env[name] for name in ("GH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN") if name in env)
        stderr = mask(stderr, known=known)
        print(stderr, file=sys.stderr)
    return ClaudeOutput(stdout=stdout, stderr=stderr, timed_out=timed_out)


def _text(value: str | bytes | None) -> str:
    """Partial output from a stopped process as text: TimeoutExpired holds bytes, text or None."""
    if value is None:
        return ""
    return value.decode("utf-8", errors="replace") if isinstance(value, bytes) else value


def _run_claude(command: list[str], env: dict[str, str]) -> str:
    """Run the Claude Code command with no time limit and return its output (see
    run_claude_process); harness-step on the owner's computer uses this."""
    return run_claude_process(command, env).stdout


def trusted_accounts(project: Project) -> frozenset[str]:
    """The logins whose comments the harness trusts: every approver, the project's agent App and
    GitHub Actions.

    Why: run records, freeze points and owner commands are read from PR comments, which anyone
    with access could post; only these authors count.

    How: the approvers come from approvers(project) (spec 001 AC13 to AC15). The agent App's
    login is "<slug>[bot]" with the slug from VIDHI_AGENT_SLUG, never a fixed name, so each project
    can name its App freely. A slug GitHub could not have issued raises ValueError instead of being
    trusted.
    """
    trusted = {ACTIONS_BOT, *approvers(project)}
    slug = os.environ.get(AGENT_SLUG_VARIABLE, "")
    if slug:
        if not SLUG.fullmatch(slug):
            raise ValueError(f"{AGENT_SLUG_VARIABLE} is not a GitHub App slug: {slug!r}")
        trusted.add(f"{slug}[bot]")
    return frozenset(trusted)


def approvers(project: Project) -> frozenset[str]:
    """The logins of the project's approvers, read from the variable the settings name.

    Why: a gate passes only on a comment from a person the project names as an approver, and a
    project may name several (spec 001 AC13, AC15). A bot login can never be one, or something a
    team run posts could pass a gate (AC13). No approver means no gate passes (AC14).

    How:
    1. read the variable, with "" as the default, so an unset variable gives an empty set;
    2. split it on commas and strip the spaces around each piece;
    3. skip empty pieces, so "a,,b ," and " , ," are fine;
    4. raise ValueError naming the variable and the login if a piece ends in [bot];
    5. return the rest as a frozenset (order does not matter, and it cannot be changed later).
    """
    names = os.environ.get(project.owner_variable, "")
    stripped_names: list[str] = []
    for name in names.split(","):
        stripped = name.strip()
        # An empty string is false, so this skips the pieces around stray commas.
        if stripped:
            if stripped.endswith("[bot]"):
                raise ValueError(
                    f"{project.owner_variable} may not include a bot login: {stripped!r}"
                )
            stripped_names.append(stripped)
    return frozenset(stripped_names)


def client_for(project: Project) -> GitHubClient:
    """A GitHub client for the project's repository; exits if no token is set.

    Why two names: the owner runs the commands with GITHUB_TOKEN, while inside a team run the
    agent App's token is GH_TOKEN (see minimal_env) and harness-ledger must work there too.
    GITHUB_TOKEN wins when both are set, as before.
    """
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        print(
            "Set GITHUB_TOKEN or GH_TOKEN (for example GITHUB_TOKEN=$(gh auth token)).",
            file=sys.stderr,
        )
        sys.exit(2)
    return GitHubClient(token=token, repository=project.repository)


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
        github = client_for(project)
        code = run_step(
            sys.argv[1],
            int(sys.argv[2]),
            project=project,
            github=github,
            claude=_run_claude,
            trusted=trusted_accounts(project),
            approvers=approvers(project),
            generic_dir=rules_dir,
            repo=Path.cwd(),
        )
    except (ProjectConfigError, GitHubError, AppTokenError, ValueError) as error:
        print(error, file=sys.stderr)
        code = 1
    sys.exit(code)
