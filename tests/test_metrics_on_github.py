"""The weekly metrics run on GitHub: the reusable workflow, the project's caller, and the settings
that let only the run write the metrics branch. Workflows are checked as text (no YAML library is
part of the stack) and GitHub is FakeGh."""

import re
import shutil
from pathlib import Path

import pytest

from tests.ghfake import FakeGh, good_environment, good_metrics_ruleset
from vidhi.core.project import load_project
from vidhi.services.github_settings import apply
from vidhi.services.metrics_settings import metrics_changes, metrics_checks

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "metrics.yml"
CALLER = ROOT / "project-template" / ".github" / "workflows" / "vidhi-metrics.yml"
GUIDE = ROOT / "docs" / "setup-guide.md"


def workflow() -> str:
    """The reusable workflow's text."""
    return WORKFLOW.read_text("utf-8")


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A project from the template, on GitHub as acme/shop."""
    shutil.copytree(ROOT / "project-template", tmp_path, dirs_exist_ok=True)
    settings = tmp_path / ".harness" / "project.toml"
    text = settings.read_text("utf-8")
    text = text.replace('"<short-project-id>"', '"shop"').replace('"<owner>/<repo>"', '"acme/shop"')
    settings.write_text(text, encoding="utf-8")
    return tmp_path


@pytest.mark.spec010_AC1
def test_the_caller_holds_only_the_triggers_permissions_and_the_call() -> None:
    """A weekly schedule, a manual start and one job that calls the workflow."""
    text = CALLER.read_text("utf-8")
    assert re.search(r"(?m)^\s*- cron: ['\"]\d+ \d+ \* \* \d['\"]", text)
    assert "workflow_dispatch:" in text
    assert "uses: rsoman/vidhi-ai/.github/workflows/metrics.yml@v" in text
    assert "run:" not in text and "steps:" not in text
    for permission in ("contents", "pull-requests", "issues", "checks"):
        assert f"  {permission}: read" in text
    assert "write" not in text.split("permissions:", 1)[1].split("jobs:", 1)[0]


@pytest.mark.spec010_AC2
def test_a_start_date_is_passed_on_and_is_not_published() -> None:
    """The owner's date reaches the command; only a run without one publishes."""
    assert "since: ${{ inputs.since || '' }}" in CALLER.read_text("utf-8")
    text = workflow()
    dated = next(line for line in text.splitlines() if '--since "$SINCE"' in line)
    assert "--publish" not in dated
    assert "--publish vidhi-metrics" in text
    upload = text.split("actions/upload-artifact", 1)[1]
    assert "include-hidden-files: true" in upload  # the files sit under .harness/
    assert "retention-days: 90" in upload


@pytest.mark.spec010_AC10
def test_the_only_secret_is_the_write_key_passed_by_name_and_no_claude_runs() -> None:
    """One secret, named on both sides; nothing else of the project's is handed over."""
    text, caller = workflow(), CALLER.read_text("utf-8")
    assert set(re.findall(r"secrets\.([A-Z0-9_]+)", text + caller)) == {"VIDHI_METRICS_KEY"}
    assert "VIDHI_METRICS_KEY: ${{ secrets.VIDHI_METRICS_KEY }}" in caller
    assert "secrets: inherit" not in caller
    assert "environment: vidhi-metrics" in text
    assert "claude" not in text.lower()


@pytest.mark.spec010_AC5
def test_the_workflow_checks_out_the_default_branch_with_the_key() -> None:
    """The reviewed settings are used, and a missing key stops the run before the checkout, which
    would otherwise fall back to the workflow's own token."""
    text = workflow()
    assert "ref: ${{ github.event.repository.default_branch }}" in text
    assert "ssh-key: ${{ secrets.VIDHI_METRICS_KEY }}" in text
    assert text.index('if [ -z "$KEY" ]') < text.index("actions/checkout")
    for line in text.splitlines():
        if line.strip().startswith(("run:", "uvx")):
            assert "${{" not in line


@pytest.mark.spec010_AC11
def test_the_workflow_runs_the_stamped_version_after_the_health_check() -> None:
    """The project's version pins are checked before anything is read."""
    text = workflow()
    assert re.search(r"repository: rsoman/vidhi-ai\s+ref: v\d+\.\d+\.\d+", text)
    assert text.index("harness-doctor") < text.index("harness-metrics --export")


@pytest.mark.spec010_AC5
def test_setup_creates_the_branch_rule_and_the_environment(project: Path) -> None:
    """Applying the offered changes leaves nothing to do and every check ok."""
    gh = FakeGh()
    changes = metrics_changes(gh, "acme/shop")
    assert [c.name for c in changes] == [
        "ruleset vidhi: metrics branch",
        "environment vidhi-metrics",
    ]
    assert [apply(gh, change) for change in changes] == [None, None]
    (ruleset,) = gh.rulesets.values()
    assert ruleset == good_metrics_ruleset()
    assert all(change.done for change in metrics_changes(gh, "acme/shop"))
    gh.environments["vidhi-metrics"]["secrets"] = ["VIDHI_METRICS_KEY"]
    assert {c.state for c in metrics_checks(gh, load_project(project))} == {"ok"}
    assert not any("secrets" in path for method, path, _ in gh.calls if method != "GET")


@pytest.mark.spec010_AC5
def test_an_environment_open_to_other_branches_is_narrowed(project: Path) -> None:
    """Another allowed branch is reported, and setup removes it after asking."""
    gh = FakeGh(environments={"vidhi-metrics": good_environment()})
    gh.environments["vidhi-metrics"]["policies"][2] = {"name": "*", "type": "branch"}
    states = {c.name: c.state for c in metrics_checks(gh, load_project(project))}
    assert states["metrics environment"] == "wrong"
    change = metrics_changes(gh, "acme/shop")[1]
    assert not change.done and "*" in change.today
    assert apply(gh, change) is None
    assert gh.environments["vidhi-metrics"]["policies"] == {1: {"name": "main", "type": "branch"}}


@pytest.mark.spec010_AC5
@pytest.mark.parametrize("fault", ["wider bypass", "no update rule", "nothing"])
def test_a_branch_others_can_write_is_reported(project: Path, fault: str) -> None:
    """A wider bypass list, a missing rule or no ruleset at all is not protection."""
    ruleset = good_metrics_ruleset()
    if fault == "wider bypass":
        ruleset["bypass_actors"].append({"actor_id": 1, "actor_type": "Integration"})
    if fault == "no update rule":
        ruleset["rules"] = [r for r in ruleset["rules"] if r["type"] != "update"]
    gh = FakeGh(rulesets={} if fault == "nothing" else {8: ruleset})
    states = {c.name: c.state for c in metrics_checks(gh, load_project(project))}
    assert states["metrics branch protection"] in ("wrong", "missing")


@pytest.mark.spec010_AC10
def test_a_missing_key_is_named_and_an_unreadable_one_is_not_passed(project: Path) -> None:
    """The secret is looked for by name in the environment."""
    gh = FakeGh(
        rulesets={8: good_metrics_ruleset()}, environments={"vidhi-metrics": good_environment()}
    )
    gh.environments["vidhi-metrics"]["secrets"] = []
    (check,) = [c for c in metrics_checks(gh, load_project(project)) if c.name == "metrics key"]
    assert check.state == "missing" and "VIDHI_METRICS_KEY" in check.detail
    gh.refuse = {"GET .*": "no access"}
    assert {c.state for c in metrics_checks(gh, load_project(project))} == {"not checked"}


@pytest.mark.spec010_AC1
def test_a_project_without_the_caller_is_not_asked_for_metrics_settings(project: Path) -> None:
    """Metrics are opted into by the caller file."""
    (project / ".github" / "workflows" / "vidhi-metrics.yml").unlink()
    assert metrics_checks(FakeGh(), load_project(project)) == []


@pytest.mark.spec010_AC12
def test_the_guide_and_the_release_notes_cover_the_new_setup() -> None:
    """Everything an owner must add is named, with the commands for the key."""
    guide = GUIDE.read_text("utf-8")
    for needed in (
        "vidhi-metrics.yml",
        "vidhi: metrics branch",
        "ssh-keygen",
        "gh repo deploy-key add",
        "gh secret set VIDHI_METRICS_KEY --env vidhi-metrics",
        "60 days",
    ):
        assert needed in guide, needed
    changelog = (ROOT / "CHANGELOG.md").read_text("utf-8").split("## Unreleased", 1)[1]
    assert "vidhi-metrics.yml" in changelog.split("\n## ", 1)[0]
