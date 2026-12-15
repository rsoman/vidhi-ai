"""The GitHub settings a harness version needs, read and changed through the owner's gh
(spec 003 AC4, AC14 to AC20; ADR 0004).

Why gh: the owner's gh keeps its own sign-in, so neither harness-init nor harness-doctor ever
holds a token (AC17). Every call goes through the Gh protocol, which GhCli implements with
`gh api` and the tests implement in memory.

What a version needs is listed here once, and the setup guide lists the same names; vidhi-ai's
tests fail when a workflow reads a variable or secret that is in neither (AC4, check C6).
"""

import json
import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol, cast

from vidhi.core.project import Project
from vidhi.core.secret_scan import mask

# Repository variables the version's workflows read, with what goes in each (AC4). The approvers'
# variable is named by the project (owner_variable); HARNESS_OWNER is the template's name.
REQUIRED_VARIABLES: dict[str, str] = {
    "HARNESS_OWNER": "the approvers' GitHub logins, comma-separated",
    "VIDHI_AGENT_SLUG": "the agent App's slug (the name in its URL)",
    "VIDHI_AGENT_APP_ID": "the agent App's numeric App ID, read by review.yml",
}
# Variables a workflow reads but a project may leave unset: the doctor does not ask for them.
OPTIONAL_VARIABLES: dict[str, str] = {
    "VIDHI_AUTO_REVIEW": "off switches automatic review off; unset or on keeps it on (review.yml)",
}
# Secrets the version's workflows read, each naming the workflow that needs it (spec 003 AC3).
# review.yml is the first (spec 004 AC16): it runs Claude on the owner's subscription and posts
# as the agent App, so it needs the subscription token and the App's private key.
REQUIRED_SECRETS: dict[str, str] = {
    "CLAUDE_CODE_OAUTH_TOKEN": "the owner's Claude subscription token, read by review.yml",
    "VIDHI_AGENT_KEY": "the agent App's private key (the .pem contents), read by review.yml",
}
APP_ID_VARIABLE = "VIDHI_AGENT_APP_ID"
# The checks a PR must pass before merge: the test guard's check run (the caller job's name, a
# slash, the reusable workflow's job name) and the walkthrough gate's commit status.
REQUIRED_CHECKS: tuple[str, ...] = ("harness/walkthrough", "test-guard / test-guard")
SLUG_VARIABLE = "VIDHI_AGENT_SLUG"
RULESET_NAME = "vidhi: default branch"
# The repository admin role in a ruleset's bypass list (actor type RepositoryRole, id 5). Read
# from the owner's own ruleset on rsoman/vidhi-ai (plan 003). On a personal repository the admin
# is the owner.
ADMIN_BYPASS: dict[str, Any] = {
    "actor_id": 5,
    "actor_type": "RepositoryRole",
    "bypass_mode": "always",
}
GUIDE_SECTION = "docs/setup-guide.md#step-6-set-up-github"
# gh prints "... (HTTP 404)" at the end of an error; group 1 is the status.
HTTP_STATUS = re.compile(r"\(HTTP (\d{3})\)")
SLUG = re.compile(r"[a-z0-9][a-z0-9-]*")


class AppCheckError(Exception):
    """The agent App check could not run; the message says why (AC20)."""


@dataclass(frozen=True)
class GhResult:
    """One `gh api` answer: ok and the parsed JSON, or the HTTP status (when known) and gh's
    error text."""

    ok: bool
    status: int | None
    data: Any
    error: str


class Gh(Protocol):
    """One GitHub REST call through the owner's sign-in. GhCli in real use, a fake in tests."""

    def api(self, method: str, path: str, body: dict[str, Any] | None = None) -> GhResult:
        """Call `method path` (path without a leading slash) with an optional JSON body."""
        ...


class GhCli:
    """Gh through the `gh` command line, with the owner's own sign-in.

    The token never passes through here: gh reads it from its own store. The body goes on stdin
    (`--input -`), so no value appears in a process list.
    """

    def api(self, method: str, path: str, body: dict[str, Any] | None = None) -> GhResult:
        """Run `gh api` and turn its exit code and output into a GhResult.

        How: exec form (no shell), so Windows finds gh.exe on PATH without a shell's help. A
        missing gh is reported like any refusal, so the caller names it and moves on.
        """
        command = ["gh", "api", "-X", method, "-H", "Accept: application/vnd.github+json", path]
        payload = None
        if body is not None:
            command += ["--input", "-"]
            payload = json.dumps(body)
        try:
            result = subprocess.run(  # noqa: S603 (fixed command, values only as arguments)
                command, input=payload, capture_output=True, text=True, check=False
            )
        except OSError:
            return GhResult(False, None, None, "gh is not installed or not on PATH")
        if result.returncode != 0:
            error = (result.stderr or result.stdout).strip().removeprefix("gh: ")
            found = HTTP_STATUS.search(error)
            return GhResult(False, int(found.group(1)) if found else None, None, error)
        try:
            data: Any = json.loads(result.stdout) if result.stdout.strip() else None
        except ValueError:
            data = None
        return GhResult(True, 200, data, "")


def reason(result: GhResult) -> str:
    """gh's error text, masked in case it quotes a token or key (AC17), on one line."""
    return mask(result.error).replace("\n", " ").strip() or "no reason given"


# Changes the setup command can make (AC15, AC16) ------------------------------------------------


@dataclass(frozen=True)
class Change:
    """One setting the command can apply: its value today and the new one, and the call that
    makes it. done means it already has the new value and is not asked about."""

    name: str
    today: str
    new: str
    done: bool
    method: str
    path: str
    body: dict[str, Any] = field(default_factory=dict[str, Any])


class GitHubUnreachable(Exception):
    """The repository itself could not be read, so no setting can be compared or changed."""


def wanted_ruleset() -> dict[str, Any]:
    """The ruleset the command creates (AC16): changes to the default branch only through a PR
    with one approval, the harness checks required, and only the repository admin may bypass."""
    return {
        "name": RULESET_NAME,
        "target": "branch",
        "enforcement": "active",
        "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
        "bypass_actors": [ADMIN_BYPASS],
        "rules": [
            {
                "type": "pull_request",
                "parameters": {
                    "required_approving_review_count": 1,
                    "dismiss_stale_reviews_on_push": False,
                    "require_code_owner_review": False,
                    "require_last_push_approval": False,
                    "required_review_thread_resolution": False,
                },
            },
            {
                "type": "required_status_checks",
                "parameters": {
                    "strict_required_status_checks_policy": False,
                    "required_status_checks": [{"context": check} for check in REQUIRED_CHECKS],
                },
            },
        ],
    }


def planned_changes(
    gh: Gh, repository: str, *, owner_variable: str, approvers: tuple[str, ...], agent_slug: str
) -> list[Change]:
    """The three settings of AC16, each with its value today, in the order they are asked.

    How:
    1. read the repository first; if that fails, nothing else can be read, so raise
       GitHubUnreachable with gh's reason;
    2. each variable: read it (404 means not set) and compare; the approvers as a set, so order
       and spaces do not count;
    3. the protection: read the effective state (protection_state) and, when it falls short,
       plan to create the harness's ruleset, or update it when one by that name exists.
    """
    repo = gh.api("GET", f"repos/{repository}")
    if not repo.ok:
        raise GitHubUnreachable(reason(repo))
    changes = [
        _variable_change(gh, repository, owner_variable, ", ".join(approvers), as_set=True),
        _variable_change(gh, repository, SLUG_VARIABLE, agent_slug, as_set=False),
    ]
    branch = str(cast(dict[str, Any], repo.data).get("default_branch", "main"))
    state = protection_state(gh, repository, branch)
    new = (
        f"ruleset '{RULESET_NAME}': PR with 1 approval, required checks "
        f"{', '.join(REQUIRED_CHECKS)}, only admins bypass"
    )
    existing = _ruleset_id(gh, repository, RULESET_NAME)
    method, path = (
        ("PUT", f"repos/{repository}/rulesets/{existing}")
        if existing is not None
        else ("POST", f"repos/{repository}/rulesets")
    )
    changes.append(
        Change(
            f"ruleset {RULESET_NAME}",
            state.summary,
            new,
            state.complete,
            method,
            path,
            wanted_ruleset(),
        )
    )
    return changes


def _variable_change(gh: Gh, repository: str, name: str, value: str, *, as_set: bool) -> Change:
    """The change for one repository variable: POST when not set, PATCH when set to another
    value. A value that cannot be read is shown as such, and POST is tried."""
    result = gh.api("GET", f"repos/{repository}/actions/variables/{name}")
    body = {"name": name, "value": value}
    if result.ok:
        today = str(cast(dict[str, Any], result.data).get("value", ""))
        same = _logins(today) == _logins(value) if as_set else today == value
        return Change(
            f"variable {name}",
            today,
            value,
            same,
            "PATCH",
            f"repos/{repository}/actions/variables/{name}",
            body,
        )
    today = "not set" if result.status == 404 else f"could not read ({reason(result)})"
    return Change(
        f"variable {name}",
        today,
        value,
        False,
        "POST",
        f"repos/{repository}/actions/variables",
        body,
    )


def _logins(text: str) -> frozenset[str]:
    """The logins in a comma-separated variable, as a set, ignoring spaces and empty pieces."""
    return frozenset(piece.strip() for piece in text.split(",") if piece.strip())


def _ruleset_id(gh: Gh, repository: str, name: str) -> int | None:
    """The id of the repository's ruleset with this name, or None."""
    result = gh.api("GET", f"repos/{repository}/rulesets")
    data: object = result.data
    if not result.ok or not isinstance(data, list):
        return None
    for item in cast(list[dict[str, Any]], data):
        if item.get("name") == name:
            return int(item["id"])
    return None


def apply(gh: Gh, change: Change) -> str | None:
    """Make one change; None when GitHub took it, else the reason it refused (masked, AC18)."""
    result = gh.api(change.method, change.path, change.body)
    return None if result.ok else reason(result)


# Reading the protection (shared by the command and the doctor) ----------------------------------


@dataclass(frozen=True)
class Protection:
    """The default branch's protection as rulesets give it.

    readable is False when a read was refused; then reason says why. pull_request means some
    counted ruleset asks for a PR with at least one approval; checks are the required checks of
    counted rulesets; others_bypass means a ruleset that would otherwise count lets someone
    besides the admin bypass it. A ruleset counts only when nobody but the admin may bypass it.
    """

    readable: bool
    reason: str = ""
    pull_request: bool = False
    checks: frozenset[str] = frozenset()
    others_bypass: bool = False

    @property
    def missing_checks(self) -> tuple[str, ...]:
        """The required checks of this version that no counted ruleset asks for."""
        return tuple(check for check in REQUIRED_CHECKS if check not in self.checks)

    @property
    def complete(self) -> bool:
        """Whether the protection already meets AC16."""
        return self.readable and self.pull_request and not self.missing_checks

    @property
    def summary(self) -> str:
        """The state in a few words, shown as the value today."""
        if not self.readable:
            return f"could not read ({self.reason})"
        if not self.pull_request and not self.checks:
            return "no ruleset that only admins can bypass" + (
                " (a ruleset lets others bypass)" if self.others_bypass else ""
            )
        checks = ", ".join(sorted(self.checks)) or "none"
        return (
            f"PR with approval: {'yes' if self.pull_request else 'no'}; required checks: {checks}"
        )


def protection_state(gh: Gh, repository: str, branch: str) -> Protection:
    """Read the rules on branch and the rulesets they come from (AC19).

    How:
    1. GET rules/branches/<branch> lists every active rule on the branch with its ruleset id;
    2. GET each ruleset for its bypass list; GitHub shows it only to someone who can edit the
       ruleset, so a missing list or a refused read makes the state unreadable (AC20);
    3. keep the rules of rulesets that only the admin may bypass, and read the PR rule and the
       required checks from them.
    Classic branch protection is not read (ADR 0004).
    """
    rules = gh.api("GET", f"repos/{repository}/rules/branches/{branch}")
    if not rules.ok:
        return Protection(False, reason(rules))
    items = cast(list[dict[str, Any]], rules.data or [])
    bypass_ok: dict[int, bool] = {}
    for ruleset_id in sorted({int(item["ruleset_id"]) for item in items if "ruleset_id" in item}):
        detail = gh.api("GET", f"repos/{repository}/rulesets/{ruleset_id}")
        if not detail.ok:
            return Protection(False, reason(detail))
        actors = cast(dict[str, Any], detail.data).get("bypass_actors")
        if actors is None:
            return Protection(False, f"cannot see who may bypass ruleset {ruleset_id}")
        bypass_ok[ruleset_id] = all(_is_admin(actor) for actor in cast(list[Any], actors))
    pull_request = False
    checks: set[str] = set()
    others = False
    for item in items:
        if not bypass_ok.get(int(item.get("ruleset_id", -1)), False):
            others = others or item.get("type") in ("pull_request", "required_status_checks")
            continue
        parameters = cast(dict[str, Any], item.get("parameters") or {})
        if item.get("type") == "pull_request":
            pull_request = (
                pull_request or int(parameters.get("required_approving_review_count", 0)) >= 1
            )
        if item.get("type") == "required_status_checks":
            for check in cast(list[dict[str, Any]], parameters.get("required_status_checks", [])):
                checks.add(str(check.get("context", "")))
    return Protection(True, "", pull_request, frozenset(checks), others)


def _is_admin(actor: Any) -> bool:
    """Whether a bypass entry is the repository admin role and nothing wider."""
    if not isinstance(actor, dict):
        return False
    entry = cast(dict[str, Any], actor)
    return entry.get("actor_type") == "RepositoryRole" and entry.get("actor_id") == 5


# The doctor's checks (AC19, AC20) ---------------------------------------------------------------


@dataclass(frozen=True)
class Check:
    """One GitHub check: its name, its state (ok, missing, wrong or not checked) and a detail."""

    name: str
    state: str
    detail: str

    def line(self) -> str:
        """The check as one line of output."""
        return f"{self.state}: {self.name}: {self.detail}"


def github_checks(gh: Gh, project: Project, *, app_slug: Callable[[], str]) -> list[Check]:
    """Every GitHub check for the project's repository, in a fixed order (AC19, AC20).

    app_slug returns the slug of the App installed under the owner's local key, or raises
    AppCheckError when it cannot tell. A check that cannot read what it needs is "not checked",
    which never counts as passing.
    """
    repository = project.repository
    repo = gh.api("GET", f"repos/{repository}")
    slug_value = ""
    checks: list[Check] = []
    for name in (project.owner_variable, SLUG_VARIABLE, APP_ID_VARIABLE):
        check, value = _variable_check(gh, repository, name)
        checks.append(check)
        if name == SLUG_VARIABLE:
            slug_value = value
    checks.append(_secrets_check(gh, repository))
    if repo.ok:
        branch = str(cast(dict[str, Any], repo.data).get("default_branch", "main"))
        state = protection_state(gh, repository, branch)
    else:
        state = Protection(False, reason(repo))
    checks += _protection_checks(state)
    checks.append(_app_check(app_slug, slug_value))
    return checks


def _variable_check(gh: Gh, repository: str, name: str) -> tuple[Check, str]:
    """One variable: set and sensible. Returns the check and the value read ("" if none)."""
    result = gh.api("GET", f"repos/{repository}/actions/variables/{name}")
    label = f"variable {name}"
    if not result.ok:
        if result.status == 404:
            return Check(label, "missing", "not set"), ""
        return Check(label, "not checked", reason(result)), ""
    value = str(cast(dict[str, Any], result.data).get("value", "")).strip()
    if not value:
        return Check(label, "missing", "set but empty"), ""
    if name == SLUG_VARIABLE:
        if not SLUG.fullmatch(value):
            return Check(label, "wrong", f"{value!r} is not a GitHub App slug"), value
        return Check(label, "ok", value), value
    if name == APP_ID_VARIABLE:
        # create-github-app-token takes the App ID, a number; a slug or client ID here fails
        # only when the review runs, so it is caught now.
        if not value.isdigit():
            return Check(label, "wrong", f"{value!r} is not a numeric App ID"), value
        return Check(label, "ok", value), value
    bots = sorted(login for login in _logins(value) if login.endswith("[bot]"))
    if bots:
        return Check(label, "wrong", f"a bot cannot be an approver: {', '.join(bots)}"), value
    return Check(label, "ok", ", ".join(sorted(_logins(value)))), value


def _secrets_check(gh: Gh, repository: str) -> Check:
    """Secrets by name only: those this version needs must exist; the rest are listed by name.

    GET actions/secrets returns names and dates, never values, and nothing else is called.
    """
    result = gh.api("GET", f"repos/{repository}/actions/secrets")
    if not result.ok:
        return Check("secrets", "not checked", reason(result))
    data = cast(dict[str, Any], result.data or {})
    names = sorted(
        str(item["name"]) for item in cast(list[dict[str, Any]], data.get("secrets", []))
    )
    missing = [name for name in REQUIRED_SECRETS if name not in names]
    present = ", ".join(names) or "none"
    if missing:
        return Check("secrets", "missing", f"needed: {', '.join(missing)}; present: {present}")
    needed = ", ".join(REQUIRED_SECRETS) or "none"
    return Check("secrets", "ok", f"needed: {needed}; present: {present}")


def _protection_checks(state: Protection) -> list[Check]:
    """The protection and the required checks, from one reading of the rulesets."""
    if not state.readable:
        return [
            Check("default branch protection", "not checked", state.reason),
            Check("required checks", "not checked", state.reason),
        ]
    if state.pull_request:
        protection = Check("default branch protection", "ok", "PR with 1 approval, admins bypass")
    elif state.others_bypass:
        protection = Check(
            "default branch protection",
            "wrong",
            "a ruleset asks for a PR but lets others than the admin bypass it",
        )
    else:
        protection = Check("default branch protection", "missing", "no PR rule with an approval")
    if state.missing_checks:
        required = Check(
            "required checks", "missing", f"not required: {', '.join(state.missing_checks)}"
        )
    else:
        required = Check("required checks", "ok", ", ".join(REQUIRED_CHECKS))
    return [protection, required]


def _app_check(app_slug: Callable[[], str], expected: str) -> Check:
    """The agent App is installed on the repository and is the App the variable names."""
    try:
        slug = app_slug()
    except AppCheckError as error:
        return Check("agent App", "not checked", mask(str(error)))
    if expected and slug != expected:
        return Check(
            "agent App", "wrong", f"installed App is {slug}, but {SLUG_VARIABLE} is {expected}"
        )
    return Check("agent App", "ok", f"{slug} is installed")
