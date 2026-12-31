"""An in-memory GitHub reached the way the setup command and the doctor reach it: `gh api` calls
(spec 003 AC14 to AC20, ADR 0004). No network, no token.

Only the endpoints the harness uses are known; any other call fails the test loudly, so a new
call cannot slip in unnoticed.
"""

import re
from dataclasses import dataclass, field
from typing import Any

from vidhi.adapters.github_cli import GhResult
from vidhi.core.labels import LABELS

ADMIN_BYPASS = [{"actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": "always"}]


@dataclass
class FakeGh:
    """One repository's variables, secrets and rulesets, changed only through api().

    refuse maps "METHOD path-regex" to the reason gh would print, so a test can make GitHub refuse
    one change (AC18) or one read (AC20). calls records every call made, in order.
    """

    repository: str = "acme/shop"
    default_branch: str = "main"
    variables: dict[str, str] = field(default_factory=dict[str, str])
    secrets: list[str] = field(default_factory=list[str])
    rulesets: dict[int, dict[str, Any]] = field(default_factory=dict[int, dict[str, Any]])
    refuse: dict[str, str] = field(default_factory=dict[str, str])
    # The names of the check runs on the default branch's latest commit.
    check_runs: list[str] = field(default_factory=list[str])
    # name -> {"deployment_branch_policy": ..., "policies": {id: {...}}, "secrets": [names]}
    environments: dict[str, dict[str, Any]] = field(default_factory=dict[str, dict[str, Any]])
    # The repository's labels; by default every label the harness needs.
    labels: list[str] = field(default_factory=lambda: list(LABELS))
    refuse_status: int = 403
    # Labels GitHub refuses to create, with the reason.
    refuse_labels: dict[str, str] = field(default_factory=dict[str, str])
    calls: list[tuple[str, str, Any]] = field(default_factory=list[tuple[str, str, Any]])
    private: bool = False
    # The signed-in person, the files on the default branch and the open pull requests
    # (number -> the files it changes).
    login: str = "ravi"
    default_files: list[str] = field(default_factory=list[str])
    pulls: dict[int, list[str]] = field(default_factory=dict[int, list[str]])
    # Pull requests that come from another person's copy of the repository.
    forks: set[int] = field(default_factory=set[int])

    def api(self, method: str, path: str, body: dict[str, Any] | None = None) -> GhResult:
        """Answer one call as GitHub would, or refuse it when self.refuse says so."""
        self.calls.append((method, path, body))
        for key, reason in self.refuse.items():
            want_method, pattern = key.split(" ", 1)
            if want_method == method and re.fullmatch(pattern, path):
                return GhResult(ok=False, status=self.refuse_status, data=None, error=reason)
        repo = f"repos/{self.repository}"
        variable = re.fullmatch(rf"{repo}/actions/variables/([A-Za-z0-9_]+)", path)
        ruleset = re.fullmatch(rf"{repo}/rulesets/(\d+)", path)
        if method == "GET" and path == repo:
            facts = {"default_branch": self.default_branch, "full_name": self.repository}
            return _ok({**facts, "private": self.private})
        extra = self._setup_reads(method, path, repo)
        if extra is not None:
            return extra
        if method == "GET" and variable:
            name = variable.group(1)
            if name not in self.variables:
                return GhResult(ok=False, status=404, data=None, error="Not Found (HTTP 404)")
            return _ok({"name": name, "value": self.variables[name]})
        if method == "POST" and path == f"{repo}/actions/variables":
            assert body is not None
            self.variables[body["name"]] = body["value"]
            return _ok({})
        if method == "PATCH" and variable:
            assert body is not None
            self.variables[variable.group(1)] = body["value"]
            return _ok({})
        if method == "GET" and path.split("?")[0] == f"{repo}/actions/secrets":
            names = [{"name": name} for name in self.secrets]
            return _ok({"total_count": len(names), "secrets": names})
        if path.split("?")[0] == f"{repo}/labels":
            return self._labels(method, path, body)
        if method == "GET" and path == f"{repo}/rulesets":
            return _ok([{"id": key, "name": value["name"]} for key, value in self.rulesets.items()])
        if method == "GET" and ruleset:
            found = self.rulesets.get(int(ruleset.group(1)))
            if found is None:
                return GhResult(ok=False, status=404, data=None, error="Not Found (HTTP 404)")
            return _ok({"id": int(ruleset.group(1)), **found})
        if method == "POST" and path == f"{repo}/rulesets":
            assert body is not None
            new_id = max(self.rulesets, default=100) + 1
            self.rulesets[new_id] = dict(body)
            return _ok({"id": new_id, **body})
        if method == "PUT" and ruleset:
            assert body is not None
            self.rulesets[int(ruleset.group(1))] = dict(body)
            return _ok({"id": int(ruleset.group(1)), **body})
        if method == "GET" and path.startswith(f"{repo}/commits/{self.default_branch}/check-runs"):
            return _ok({"check_runs": [{"name": name} for name in self.check_runs]})
        branch = re.fullmatch(rf"{repo}/rules/branches/([A-Za-z0-9_-]+)", path)
        if method == "GET" and branch:
            return _ok(self._branch_rules(branch.group(1)))
        if path.startswith(f"{repo}/environments/"):
            answer = self._environment(method, path.removeprefix(f"{repo}/environments/"), body)
            if answer is not None:
                return answer
        raise AssertionError(f"unexpected gh api call: {method} {path}")

    def _setup_reads(self, method: str, path: str, repo: str) -> GhResult | None:
        """What the guided setup reads: the signed-in person, files and open pull requests."""
        if method != "GET":
            return None
        if path == f"{repo}/actions/organization-secrets?per_page=100":
            return _ok({"total_count": 0, "secrets": []})
        if path == "user":
            return _ok({"login": self.login})
        content = re.fullmatch(rf"{repo}/contents/(.+)", path)
        if content:
            if content.group(1) in self.default_files:
                return _ok({"path": content.group(1)})
            return GhResult(ok=False, status=404, data=None, error="Not Found (HTTP 404)")
        if path.startswith(f"{repo}/pulls?"):
            web = f"https://github.com/{self.repository}/pull"
            listed = [
                {
                    "number": number,
                    "html_url": f"{web}/{number}",
                    "head": {
                        "repo": {"full_name": "x/fork" if number in self.forks else self.repository}
                    },
                }
                for number in self.pulls
            ]
            return _ok(listed)
        files = re.fullmatch(rf"{repo}/pulls/(\d+)/files\?per_page=100", path)
        if files:
            return _ok([{"filename": name} for name in self.pulls[int(files.group(1))]])
        return None

    def _labels(self, method: str, path: str, body: dict[str, Any] | None) -> GhResult:
        """List one page of labels, or create one."""
        if method == "GET":
            size, page = (int(n) for n in re.findall(r"(?:per_page|page)=(\d+)", path))
            return _ok([{"name": name} for name in self.labels[size * (page - 1) : size * page]])
        assert method == "POST"
        assert body is not None
        if body["name"] in self.refuse_labels:
            reason = self.refuse_labels[body["name"]]
            return GhResult(ok=False, status=403, data=None, error=reason)
        self.labels.append(body["name"])
        return _ok({})

    def _environment(self, method: str, rest: str, body: dict[str, Any] | None) -> GhResult | None:
        """The environment endpoints, or None for one the harness does not use."""
        name, _, tail = rest.partition("/")
        found = self.environments.get(name)
        if method == "PUT" and not tail:
            assert body is not None
            found = self.environments.setdefault(name, {"policies": {}, "secrets": []})
            found.update(body)
            return _ok({"name": name, **body})
        if found is None:
            return GhResult(ok=False, status=404, data=None, error="Not Found (HTTP 404)")
        if method == "GET" and not tail:
            policy = found.get("deployment_branch_policy")
            rules = found.get("protection_rules", [])
            return _ok(
                {"name": name, "deployment_branch_policy": policy, "protection_rules": rules}
            )
        if method == "GET" and tail == "secrets":
            return _ok({"secrets": [{"name": secret} for secret in found["secrets"]]})
        policies: dict[int, dict[str, str]] = found["policies"]
        if method == "GET" and tail == "deployment-branch-policies":
            return _ok({"branch_policies": [{"id": k, **v} for k, v in policies.items()]})
        if method == "POST" and tail == "deployment-branch-policies":
            assert body is not None
            policies[max(policies, default=0) + 1] = dict(body)
            return _ok(body)
        removed = re.fullmatch(r"deployment-branch-policies/(\d+)", tail)
        if method == "DELETE" and removed:
            del policies[int(removed.group(1))]
            return _ok(None)
        return None

    def _branch_rules(self, branch: str) -> list[dict[str, Any]]:
        """The rules of every active ruleset aimed at the branch, as GitHub lists them."""
        rules: list[dict[str, Any]] = []
        for key, value in self.rulesets.items():
            include = value.get("conditions", {}).get("ref_name", {}).get("include", [])
            default = branch == self.default_branch and "~DEFAULT_BRANCH" in include
            aimed = default or f"refs/heads/{branch}" in include
            if value.get("enforcement") == "active" and aimed:
                rules += [{**rule, "ruleset_id": key} for rule in value.get("rules", [])]
        return rules


def _ok(data: Any) -> GhResult:
    """A successful answer carrying data."""
    return GhResult(ok=True, status=200, data=data, error="")


def good_environment() -> dict[str, Any]:
    """The metrics environment as it should be: default branch only, holding the key."""
    return {
        "deployment_branch_policy": {"protected_branches": False, "custom_branch_policies": True},
        "policies": {1: {"name": "main", "type": "branch"}},
        "secrets": ["VIDHI_METRICS_KEY"],
    }


def good_metrics_ruleset() -> dict[str, Any]:
    """The ruleset of the metrics branch: only deploy keys and the admin may write it."""
    return {
        "name": "vidhi: metrics branch",
        "target": "branch",
        "enforcement": "active",
        "conditions": {"ref_name": {"include": ["refs/heads/vidhi-metrics"], "exclude": []}},
        "bypass_actors": [
            *ADMIN_BYPASS,
            {"actor_id": None, "actor_type": "DeployKey", "bypass_mode": "always"},
        ],
        "rules": [{"type": t} for t in ("creation", "update", "deletion", "non_fast_forward")],
    }


def good_ruleset(checks: tuple[str, ...]) -> dict[str, Any]:
    """A ruleset that meets AC16: PR, one approval, the given checks, only admins bypass."""
    return {
        "name": "protect-main",
        "target": "branch",
        "enforcement": "active",
        "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
        "bypass_actors": ADMIN_BYPASS,
        "rules": [
            {"type": "pull_request", "parameters": {"required_approving_review_count": 1}},
            {
                "type": "required_status_checks",
                "parameters": {
                    "strict_required_status_checks_policy": False,
                    "required_status_checks": [{"context": check} for check in checks],
                },
            },
        ],
    }
