"""An in-memory GitHub reached the way the setup command and the doctor reach it: `gh api` calls
(spec 003 AC14 to AC20, ADR 0004). No network, no token.

Only the endpoints the harness uses are known; any other call fails the test loudly, so a new
call cannot slip in unnoticed.
"""

import re
from dataclasses import dataclass, field
from typing import Any

from vidhi.adapters.github_cli import GhResult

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
    calls: list[tuple[str, str, Any]] = field(default_factory=list[tuple[str, str, Any]])

    def api(self, method: str, path: str, body: dict[str, Any] | None = None) -> GhResult:
        """Answer one call as GitHub would, or refuse it when self.refuse says so."""
        self.calls.append((method, path, body))
        for key, reason in self.refuse.items():
            want_method, pattern = key.split(" ", 1)
            if want_method == method and re.fullmatch(pattern, path):
                return GhResult(ok=False, status=403, data=None, error=reason)
        repo = f"repos/{self.repository}"
        variable = re.fullmatch(rf"{repo}/actions/variables/([A-Za-z0-9_]+)", path)
        ruleset = re.fullmatch(rf"{repo}/rulesets/(\d+)", path)
        if method == "GET" and path == repo:
            return _ok({"default_branch": self.default_branch, "full_name": self.repository})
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
        if method == "GET" and path == f"{repo}/actions/secrets":
            names = [{"name": name} for name in self.secrets]
            return _ok({"total_count": len(names), "secrets": names})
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
        if method == "GET" and path == f"{repo}/rules/branches/{self.default_branch}":
            return _ok(self._branch_rules())
        raise AssertionError(f"unexpected gh api call: {method} {path}")

    def _branch_rules(self) -> list[dict[str, Any]]:
        """The rules of every active ruleset aimed at the default branch, as GitHub lists them."""
        rules: list[dict[str, Any]] = []
        for key, value in self.rulesets.items():
            include = value.get("conditions", {}).get("ref_name", {}).get("include", [])
            aimed = "~DEFAULT_BRANCH" in include or f"refs/heads/{self.default_branch}" in include
            if value.get("enforcement") == "active" and aimed:
                rules += [{**rule, "ruleset_id": key} for rule in value.get("rules", [])]
        return rules


def _ok(data: Any) -> GhResult:
    """A successful answer carrying data."""
    return GhResult(ok=True, status=200, data=data, error="")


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
