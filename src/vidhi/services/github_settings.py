"""The GitHub settings this version needs, checked and changed through the owner's gh. Tests fail if
a workflow reads one that is missing from this list or the setup guide.
"""

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any, cast

from vidhi.adapters.github_cli import AppCheckError, Gh, reason
from vidhi.core.claude_sign_in import KEY_VARIABLE, SUBSCRIPTION_VARIABLE, secret_problem
from vidhi.core.project import Project
from vidhi.core.secret_scan import mask

# Repository variables the version's workflows read, with what goes in each. The approvers' variable
# is named by the project (owner_variable); HARNESS_OWNER is the template's name.
REQUIRED_VARIABLES: dict[str, str] = {
    "HARNESS_OWNER": "the approvers' GitHub logins, comma-separated",
    "VIDHI_AGENT_SLUG": "the agent App's slug (the name in its URL)",
    "VIDHI_AGENT_APP_ID": "the agent App's numeric App ID, read by review.yml and step.yml",
}
# Variables a workflow reads but a project may leave unset: the doctor does not ask for them.
OPTIONAL_VARIABLES: dict[str, str] = {
    "VIDHI_AUTO_REVIEW": "off switches automatic review off; unset or on keeps it on (review.yml)",
    "VIDHI_PIPELINE": "on lets an approver's ready label and gate comments run steps (step.yml)",
}
# Secrets the version's workflows read, each naming the workflow that needs it. review.yml is the
# first: it runs Claude on the owner's subscription and posts as the agent App, so it needs the
# subscription token and the App's private key.
REQUIRED_SECRETS: dict[str, str] = {
    "VIDHI_AGENT_KEY": "the agent App's private key (the .pem), read by review.yml and step.yml",
}
# The secrets that sign Claude in: a project sets exactly one of them.
SIGN_IN_SECRETS: dict[str, str] = {
    SUBSCRIPTION_VARIABLE: "the owner's Claude token, read by review.yml and step.yml",
    KEY_VARIABLE: "an Anthropic API key instead of the token, read by review.yml and step.yml",
}
CLAUDE_SECRETS = " or ".join(SIGN_IN_SECRETS)
APP_ID_VARIABLE = "VIDHI_AGENT_APP_ID"
# The checks a PR must pass before merge: the test guard's check run (the caller job's name, a
# slash, the reusable workflow's job name).
REQUIRED_CHECKS: tuple[str, ...] = ("test-guard / test-guard",)
# The walkthrough gate of earlier versions. It is no longer asked for.
OLD_CHECK = "harness/walkthrough"
SLUG_VARIABLE = "VIDHI_AGENT_SLUG"
PROJECT_CHECKS_NAME = "project checks"
RULESET_NAME = "vidhi: default branch"
# The repository admin role in a ruleset's bypass list (actor type RepositoryRole, id 5). Read from
# the owner's own ruleset on rsoman/vidhi-ai. On a personal repository the admin is the owner.
ADMIN_BYPASS: dict[str, Any] = {
    "actor_id": 5,
    "actor_type": "RepositoryRole",
    "bypass_mode": "always",
}
GUIDE_SECTION = "docs/setup-guide.md#step-6-set-up-github"
SLUG = re.compile(r"[a-z0-9][a-z0-9-]*")


# Changes the setup command can make ------------------------------------------------


@dataclass(frozen=True)
class Change:
    """One setting to change: today's value, the new one and the calls that make it."""

    name: str
    today: str
    new: str
    done: bool
    method: str
    path: str
    body: dict[str, Any] = field(default_factory=dict[str, Any])
    then: tuple[tuple[str, str, dict[str, Any] | None], ...] = ()
    blocked: str = ""
    # Make every call, also after GitHub refused one.
    try_all: bool = False


class GitHubUnreachable(Exception):
    """The repository itself could not be read, so no setting can be compared or changed."""


def own_checks(names: Iterable[str]) -> tuple[str, ...]:
    """The project's own checks in names: the harness's checks, empty names and repeats left out,
    in the order given."""
    return tuple(
        dict.fromkeys(name for name in names if name and name not in (*REQUIRED_CHECKS, OLD_CHECK))
    )


def wanted_ruleset(checks: tuple[str, ...]) -> dict[str, Any]:
    """The ruleset the command creates: changes to the default branch only through a PR with one
    approval, the given checks required, and only the repository admin may bypass."""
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
                    "required_status_checks": [{"context": check} for check in checks],
                },
            },
        ],
    }


def found_check_names(gh: Gh, repository: str) -> tuple[str, ...]:
    """The project's own checks that ran on the default branch's latest commit, by name. Empty
    when GitHub cannot be read, since this only suggests names."""
    repo = gh.api("GET", f"repos/{repository}")
    if not repo.ok:
        return ()
    branch = str(cast(dict[str, Any], repo.data).get("default_branch", "main"))
    runs = gh.api("GET", f"repos/{repository}/commits/{branch}/check-runs?per_page=100")
    if not runs.ok:
        return ()
    items = cast(list[dict[str, Any]], cast(dict[str, Any], runs.data).get("check_runs", []))
    return tuple(sorted(own_checks(str(item.get("name", "")) for item in items)))


# Exempt from the argument limit: the settings setup can make, all named at the call.
def planned_changes(  # noqa: PLR0913
    gh: Gh,
    repository: str,
    *,
    owner_variable: str,
    approvers: tuple[str, ...],
    agent_slug: str,
    project_checks: tuple[str, ...],
) -> list[Change]:
    """The settings setup offers to change, each with today's value."""
    repo = gh.api("GET", f"repos/{repository}")
    if not repo.ok:
        raise GitHubUnreachable(reason(repo))
    changes = [
        _variable_change(gh, repository, owner_variable, ", ".join(approvers), as_set=True),
        _variable_change(gh, repository, SLUG_VARIABLE, agent_slug, as_set=False),
    ]
    branch = str(cast(dict[str, Any], repo.data).get("default_branch", "main"))
    state = protection_state(gh, repository, branch)
    existing = ruleset_id(gh, repository, RULESET_NAME)
    own = own_checks(project_checks)
    kept = _checks_of_ruleset(gh, repository, existing) if existing is not None else ()
    checks = tuple(dict.fromkeys((*REQUIRED_CHECKS, *own, *kept)))
    new = (
        f"ruleset '{RULESET_NAME}': PR with 1 approval, required checks "
        f"{', '.join(checks)}, only admins bypass"
    )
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
            state.complete and not state.missing_from(own),
            method,
            path,
            wanted_ruleset(checks),
        )
    )
    return changes


def variable_change(gh: Gh, repository: str, name: str, value: str) -> Change:
    """The change for one repository variable that holds a plain value."""
    return _variable_change(gh, repository, name, value, as_set=False)


def _checks_of_ruleset(gh: Gh, repository: str, ruleset: int) -> tuple[str, ...]:
    """The checks a ruleset already asks for, so that changing it never drops one."""
    result = gh.api("GET", f"repos/{repository}/rulesets/{ruleset}")
    if not result.ok:
        return ()
    rules = cast(list[dict[str, Any]], cast(dict[str, Any], result.data).get("rules", []))
    names: list[str] = []
    for rule in rules:
        if rule.get("type") == "required_status_checks":
            parameters = cast(dict[str, Any], rule.get("parameters") or {})
            for check in cast(list[dict[str, Any]], parameters.get("required_status_checks", [])):
                names.append(str(check.get("context", "")))
    return tuple(name for name in names if name)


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


def ruleset_id(gh: Gh, repository: str, name: str) -> int | None:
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
    """Make one change, its calls in order; None when GitHub took them all, else the reason it
    refused the first one it did not (masked), or with try_all each refused name with its reason.
    A blocked change makes no call."""
    if change.blocked:
        return change.blocked
    refused: list[str] = []
    for method, path, body in ((change.method, change.path, change.body), *change.then):
        result = gh.api(method, path, body)
        if not result.ok and not change.try_all:
            return reason(result)
        if not result.ok:
            refused.append(f"{(body or {}).get('name')}: {reason(result)}")
    return "; ".join(refused) or None


# Reading the protection (shared by the command and the doctor) ----------------------------------


@dataclass(frozen=True)
class Protection:
    """What the rules protect on the default branch. A rule counts only when nobody but the admin
    can skip it.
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

    def missing_from(self, names: tuple[str, ...]) -> tuple[str, ...]:
        """The given checks that no counted ruleset asks for."""
        return tuple(name for name in names if name not in self.checks)

    @property
    def complete(self) -> bool:
        """Whether the protection already is what setup asks for: pull requests only, checks on."""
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
    """Read the branch rules that apply. Older branch protection settings are not read."""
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


# The doctor's checks ---------------------------------------------------------------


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
    """Every GitHub check for the repository. A check that cannot run never counts as passing."""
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
    checks.append(_project_checks_check(state, project.required_checks))
    checks.append(_app_check(app_slug, slug_value))
    left_out = {"default branch protection", "required checks", PROJECT_CHECKS_NAME}
    return plan_notes(gh, project, checks, left_out)


# What GitHub says when the plan has no branch rules for a private repository.
PLAN_REFUSAL = "Upgrade to GitHub"
UNPROTECTED = (
    "Changes can reach the default branch without the required checks: branch rules and the "
    "weekly metrics do not work on this private repository on your GitHub plan."
)


def plan_refused(gh: Gh, repository: str) -> bool:
    """Whether GitHub refuses branch rules here because of the plan."""
    result = gh.api("GET", f"repos/{repository}/rulesets")
    return not result.ok and PLAN_REFUSAL in reason(result)


def plan_notes(gh: Gh, project: Project, checks: list[Check], names: set[str]) -> list[Check]:
    """The checks, with those the owner chose to do without turned into notes."""
    if project.branch_rules != "off" or not plan_refused(gh, project.repository):
        return checks
    return [
        Check(check.name, "note", UNPROTECTED) if check.name in names else check for check in checks
    ]


def required_on_github(gh: Gh, repository: str) -> frozenset[str]:
    """The checks the default branch's rules ask for; none when they cannot be read."""
    repo = gh.api("GET", f"repos/{repository}")
    if not repo.ok:
        return frozenset()
    branch = str(cast(dict[str, Any], repo.data).get("default_branch", "main"))
    return protection_state(gh, repository, branch).checks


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
    """Check by name that the needed secrets exist. Values are never read."""
    result = gh.api("GET", f"repos/{repository}/actions/secrets")
    if not result.ok:
        return Check("secrets", "not checked", reason(result))
    data = cast(dict[str, Any], result.data or {})
    names = sorted(
        str(item["name"]) for item in cast(list[dict[str, Any]], data.get("secrets", []))
    )
    missing = [name for name in REQUIRED_SECRETS if name not in names]
    sign_in_secret = secret_problem({name: "set" for name in names})
    if sign_in_secret:
        missing.insert(0, sign_in_secret)
    present = ", ".join(names) or "none"
    if missing:
        return Check("secrets", "missing", f"needed: {', '.join(missing)}; present: {present}")
    needed = ", ".join([CLAUDE_SECRETS, *REQUIRED_SECRETS])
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


def _project_checks_check(state: Protection, listed: tuple[str, ...]) -> Check:
    """Check that the project names its own checks and that the branch requires them."""
    own = own_checks(listed)
    if not own:
        return Check(
            PROJECT_CHECKS_NAME,
            "missing",
            "no check of the project's own is named. The harness does not run the project's full "
            "test suite, so the project needs its own check that does, required before merge. "
            'Name it in [project] required_checks in .harness/project.toml, for example ["CI / '
            f'test"], and require it on the default branch ({GUIDE_SECTION}).',
        )
    if not state.readable:
        return Check(PROJECT_CHECKS_NAME, "not checked", state.reason)
    missing = state.missing_from(own)
    if missing:
        return Check(
            PROJECT_CHECKS_NAME,
            "missing",
            f"not required on the default branch: {', '.join(missing)}. Require each in a ruleset "
            f"that only admins can bypass: run harness-init again, or see {GUIDE_SECTION}.",
        )
    return Check(PROJECT_CHECKS_NAME, "ok", ", ".join(own))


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
