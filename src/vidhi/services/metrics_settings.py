"""The GitHub settings the weekly metrics run needs, offered by the setup command and checked by
the health check: a ruleset so that only the run (with its deploy key) and the admin can write the
metrics branch, and an environment, open to the default branch only, that holds the key.

The key itself is never made, read or printed here: the owner adds it by hand.
"""

from typing import Any, cast

from vidhi.adapters.github_cli import Gh, GhResult, reason
from vidhi.core.project import Project
from vidhi.services.github_settings import ADMIN_BYPASS, Change, Check, ruleset_id

# Said by the health check and by setup, which keeps an environment's reviewers as they are.
REVIEWERS_NOTE = (
    "every run waits for a reviewer to approve it; remove the reviewers under "
    "Settings > Environments > vidhi-metrics"
)
# The names the workflow and the caller use; the setup guide lists the same ones.
BRANCH = "vidhi-metrics"
ENVIRONMENT = "vidhi-metrics"
SECRET = "VIDHI_METRICS_KEY"  # noqa: S105 (a secret's name, not its value)
ENVIRONMENT_SECRETS: dict[str, str] = {
    SECRET: "the private half of a deploy key with write access, read by metrics.yml",
}
RULESET_NAME = "vidhi: metrics branch"
CALLER = ".github/workflows/vidhi-metrics.yml"
RULES = ("creation", "update", "deletion", "non_fast_forward")
# The rules that would stop the run's push when deploy keys may not bypass them: its commit is
# unsigned, pushed directly, and has no checks of its own.
PUSH_RULES = frozenset(
    {"creation", "update", "required_signatures", "pull_request", "required_status_checks"}
)
# Any of the repository's deploy keys may bypass; only an admin can add one.
DEPLOY_KEY_BYPASS: dict[str, Any] = {
    "actor_id": None,
    "actor_type": "DeployKey",
    "bypass_mode": "always",
}


class ReadError(Exception):
    """GitHub did not answer a read, so nothing may be concluded or changed from it."""


def wanted_ruleset() -> dict[str, Any]:
    """The ruleset of the metrics branch: nobody creates, changes, deletes or force-pushes it,
    except through a deploy key or as the repository admin."""
    return {
        "name": RULESET_NAME,
        "target": "branch",
        "enforcement": "active",
        "conditions": {"ref_name": {"include": [f"refs/heads/{BRANCH}"], "exclude": []}},
        "bypass_actors": [ADMIN_BYPASS, DEPLOY_KEY_BYPASS],
        "rules": [{"type": rule} for rule in RULES],
    }


def metrics_changes(gh: Gh, repository: str) -> list[Change]:
    """The two changes setup offers for the metrics run, each with its value today."""
    return [_ruleset_change(gh, repository), _environment_change(gh, repository)]


def metrics_checks(gh: Gh, project: Project) -> list[Check]:
    """The health checks for the metrics run, or none when the project has no metrics caller."""
    if not (project.root / CALLER).is_file():
        return []
    repository = project.repository
    return [
        _protection_check(gh, repository),
        _environment_check(gh, repository),
        _secret_check(gh, repository),
    ]


def _ruleset_change(gh: Gh, repository: str) -> Change:
    """Create the branch's ruleset, or update the one by that name when it falls short.

    When the rules could not be read, the change only reports why: replacing the ruleset then
    could drop rules the owner added.
    """
    check = _protection_check(gh, repository)
    existing = ruleset_id(gh, repository, RULESET_NAME)
    method, path = (
        ("PUT", f"repos/{repository}/rulesets/{existing}")
        if existing is not None
        else ("POST", f"repos/{repository}/rulesets")
    )
    return Change(
        f"ruleset {RULESET_NAME}",
        check.detail,
        f"branch {BRANCH}: only deploy keys and admins may write it",
        check.state == "ok",
        method,
        path,
        wanted_ruleset(),
        blocked=f"could not read ({check.detail})" if check.state == "not checked" else "",
    )


def _environment_change(gh: Gh, repository: str) -> Change:
    """Make the environment usable by the default branch only.

    How:
    1. read the environment, the default branch and the allowed branches; if any read fails,
       offer a change that only reports why, so nothing is altered on a guess;
    2. set the environment to take a list of allowed branches, sending back its wait timer and
       reviewers so they stay;
    3. remove every entry that is not the default branch and add the default branch if missing.
    """
    title = f"environment {ENVIRONMENT}"
    base = f"repos/{repository}/environments/{ENVIRONMENT}"
    try:
        found = gh.api("GET", base)
        if not found.ok and found.status != 404:
            raise ReadError(reason(found))
        data = cast(dict[str, Any], found.data) if found.ok else {}
        branch = _default_branch(gh, repository)
        policies = _policies(gh, repository)
        problem = _branch_problem(data, policies, branch) if found.ok else "no such environment"
    except ReadError as error:
        today = f"could not read ({error})"
        return Change(title, today, "not changed", False, "PUT", base, blocked=today)
    wanted = (branch, "branch")
    steps: list[tuple[str, str, dict[str, Any] | None]] = [
        ("DELETE", f"{base}/deployment-branch-policies/{item['id']}", None)
        for item in policies
        if _policy(item) != wanted
    ]
    if wanted not in [_policy(item) for item in policies]:
        body = {"name": branch, "type": "branch"}
        steps.append(("POST", f"{base}/deployment-branch-policies", body))
    settings = _kept(data)
    settings["deployment_branch_policy"] = {
        "protected_branches": False,
        "custom_branch_policies": True,
    }
    today = problem or f"only {branch} may use it"
    if "reviewers" in settings:
        today = f"{today}; {REVIEWERS_NOTE}"
    return Change(
        title,
        today,
        f"only {branch} may use it; add the secret {SECRET} to it by hand",
        not problem,
        "PUT",
        base,
        settings,
        tuple(steps),
    )


def _kept(environment: dict[str, Any]) -> dict[str, Any]:
    """The environment's wait timer and reviewers, in the form an update takes, so that changing
    the allowed branches does not drop them."""
    kept: dict[str, Any] = {}
    for rule in cast(list[dict[str, Any]], environment.get("protection_rules") or []):
        if rule.get("type") == "wait_timer":
            kept["wait_timer"] = rule.get("wait_timer", 0)
        if rule.get("type") == "required_reviewers":
            kept["prevent_self_review"] = bool(rule.get("prevent_self_review"))
            kept["reviewers"] = [
                {"type": item["type"], "id": item["reviewer"]["id"]}
                for item in cast(list[dict[str, Any]], rule.get("reviewers") or [])
            ]
    return kept


def _protection_check(gh: Gh, repository: str) -> Check:
    """Whether the branch's rules are all there, only deploy keys and admins bypass them, and
    deploy keys can, so the run is able to push.

    How: read the active rules on the branch (GitHub lists them even before the branch exists),
    then each ruleset's bypass list; count only the rules of rulesets nobody wider bypasses, and
    note any ruleset that stops pushes without letting deploy keys past.
    """
    name = "metrics branch protection"
    rules = gh.api("GET", f"repos/{repository}/rules/branches/{BRANCH}")
    if not rules.ok:
        return Check(name, "not checked", reason(rules))
    items = cast(list[dict[str, Any]], rules.data or [])
    tight: dict[int, bool] = {}
    keyless: list[int] = []
    for found in sorted({int(item["ruleset_id"]) for item in items}):
        detail = gh.api("GET", f"repos/{repository}/rulesets/{found}")
        if not detail.ok:
            return Check(name, "not checked", reason(detail))
        actors = cast(dict[str, Any], detail.data).get("bypass_actors")
        if actors is None:
            return Check(name, "not checked", f"cannot see who may bypass ruleset {found}")
        listed = cast(list[dict[str, Any]], actors)
        tight[found] = all(_allowed(actor) for actor in listed)
        stops = any(i["type"] in PUSH_RULES for i in items if int(i["ruleset_id"]) == found)
        if stops and not any(actor.get("actor_type") == "DeployKey" for actor in listed):
            keyless.append(found)
    present = {item["type"] for item in items if tight[int(item["ruleset_id"])]}
    missing = [rule for rule in RULES if rule not in present]
    if missing:
        if not all(tight.values()):
            return Check(name, "wrong", "a ruleset lets others than keys and admins bypass it")
        return Check(name, "missing", f"no rule for: {', '.join(missing)}")
    if keyless:
        return Check(
            name, "wrong", f"the deploy key cannot push: ruleset {keyless[0]} does not let it by"
        )
    return Check(name, "ok", "only deploy keys and admins may write it")


def _allowed(actor: dict[str, Any]) -> bool:
    """Whether a bypass entry is the deploy keys or the repository admin role."""
    kind = actor.get("actor_type")
    return kind == "DeployKey" or (kind == "RepositoryRole" and actor.get("actor_id") == 5)


def _environment_check(gh: Gh, repository: str) -> Check:
    """Whether the environment exists, only the default branch may use it, and a scheduled run
    would not wait for someone to approve it."""
    name = "metrics environment"
    found = gh.api("GET", f"repos/{repository}/environments/{ENVIRONMENT}")
    if not found.ok:
        return _unread(name, found, "no such environment")
    data = cast(dict[str, Any], found.data)
    try:
        branch = _default_branch(gh, repository)
        problem = _branch_problem(data, _policies(gh, repository), branch)
    except ReadError as error:
        return Check(name, "not checked", str(error))
    if not problem and "reviewers" in _kept(data):
        problem = REVIEWERS_NOTE
    if problem:
        return Check(name, "wrong", problem)
    return Check(name, "ok", f"only {branch} may use it")


def _branch_problem(
    environment: dict[str, Any], policies: list[dict[str, Any]], branch: str
) -> str:
    """What is wrong with who may use the environment, or "" when only the default branch may.

    A tag with the same name does not count: it would get the key, and the branch would not.
    """
    policy = cast(dict[str, Any], environment.get("deployment_branch_policy") or {})
    if not policy.get("custom_branch_policies"):
        return "any branch may use it"
    if [_policy(item) for item in policies] == [(branch, "branch")]:
        return ""
    allowed = ", ".join(f"{name} ({kind})" for name, kind in map(_policy, policies))
    return f"allowed: {allowed or 'none'}; want the branch {branch}"


def _policy(item: dict[str, Any]) -> tuple[str, str]:
    """An allowed entry as (name, "branch" or "tag"); GitHub leaves the type out for a branch."""
    return str(item.get("name")), str(item.get("type") or "branch")


def _secret_check(gh: Gh, repository: str) -> Check:
    """Whether the environment holds the key, looked up by name; its value is never read."""
    name = "metrics key"
    result = gh.api("GET", f"repos/{repository}/environments/{ENVIRONMENT}/secrets")
    if not result.ok:
        return _unread(name, result, f"needed: {SECRET}")
    data = cast(dict[str, Any], result.data or {})
    names = [str(item["name"]) for item in cast(list[dict[str, Any]], data.get("secrets", []))]
    if SECRET not in names:
        return Check(name, "missing", f"needed: {SECRET}")
    return Check(name, "ok", SECRET)


def _unread(name: str, result: GhResult, absent: str) -> Check:
    """A refused read as a check: missing when GitHub says there is no such thing, else not
    checked."""
    if result.status == 404:
        return Check(name, "missing", absent)
    return Check(name, "not checked", reason(result))


def _policies(gh: Gh, repository: str) -> list[dict[str, Any]]:
    """The entries allowed to use the environment; none when there is no list yet. Any other
    failed read raises ReadError."""
    path = f"repos/{repository}/environments/{ENVIRONMENT}/deployment-branch-policies"
    result = gh.api("GET", path)
    if result.ok:
        data = cast(dict[str, Any], result.data)
        return cast(list[dict[str, Any]], data.get("branch_policies", []))
    if result.status == 404:
        return []
    raise ReadError(reason(result))


def _default_branch(gh: Gh, repository: str) -> str:
    """The repository's default branch; raises ReadError rather than guess a name."""
    result = gh.api("GET", f"repos/{repository}")
    if not result.ok:
        raise ReadError(reason(result))
    return str(cast(dict[str, Any], result.data)["default_branch"])
