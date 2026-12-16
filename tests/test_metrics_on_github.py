"""The weekly metrics run on GitHub: the reusable workflow, the project's caller, and the settings
that let only the run write the metrics branch. Workflows are checked as text (no YAML library is
part of the stack) and GitHub is FakeGh."""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.conftest import git
from tests.ghfake import ADMIN_BYPASS, FakeGh, good_environment, good_metrics_ruleset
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


def jobs() -> dict[str, str]:
    """The text of each job of the reusable workflow, by the job's name."""
    body = workflow().split("\njobs:\n", 1)[1]
    parts = re.split(r"(?m)^  ([a-z-]+):\n", body)
    return dict(zip(parts[1::2], parts[2::2], strict=True))


def shell_lines(text: str) -> list[str]:
    """Every line a shell runs: one-line run steps and all the lines of run blocks."""
    lines: list[str] = []
    block = None
    for line in text.splitlines():
        indent = len(line) - len(line.lstrip())
        if block is not None and (not line.strip() or indent > block):
            lines.append(line)
            continue
        block = None
        if line.strip().startswith(("run:", "- run:")):
            lines.append(line)
            block = indent if line.rstrip().endswith(("|", ">", ">-")) else None
    return lines


@pytest.mark.spec010_AC2
def test_a_start_date_is_passed_on_and_is_not_published() -> None:
    """The owner's date reaches the command, and only a run without one publishes."""
    assert "since: ${{ inputs.since || '' }}" in CALLER.read_text("utf-8")
    collect, publish = jobs()["collect"], jobs()["publish"]
    assert '--since "$SINCE"' in collect and "--publish" not in workflow()
    assert re.search(r"(?m)^    if: inputs\.since == ''$", publish)
    upload = collect.split("actions/upload-artifact", 1)[1]
    assert "include-hidden-files: true" in upload  # the files sit under .harness/
    assert "retention-days: 90" in upload


@pytest.mark.spec010_AC10
def test_the_only_secret_is_the_write_key_passed_by_name_and_no_claude_runs() -> None:
    """One secret, named on both sides; nothing else of the project's is handed over."""
    text, caller = workflow(), CALLER.read_text("utf-8")
    assert set(re.findall(r"secrets\.([A-Z0-9_]+)", text + caller)) == {"VIDHI_METRICS_KEY"}
    assert "VIDHI_METRICS_KEY: ${{ secrets.VIDHI_METRICS_KEY }}" in caller
    assert "secrets: inherit" not in caller
    assert "claude" not in text.lower()


@pytest.mark.spec010_AC5
def test_only_the_publish_job_holds_the_key_and_it_installs_nothing() -> None:
    """The key is kept away from the job that downloads and runs third-party packages."""
    collect, publish = jobs()["collect"], jobs()["publish"]
    assert "environment: vidhi-metrics" in publish and "environment:" not in collect
    assert "VIDHI_METRICS_KEY" not in collect
    assert "persist-credentials: false" in collect.split("actions/checkout", 2)[1]
    for tool in ("setup-uv", "uvx", "uv sync", "uv run", "pip ", "npm "):
        assert tool not in publish, tool
    assert "python3 -P -m vidhi.cli.metrics_publish" in publish
    assert "uvx" not in workflow()
    assert 'uv sync --locked --no-dev --project "$RUNNER_TEMP/vidhi"' in collect


@pytest.mark.spec010_AC5
def test_the_workflow_checks_out_the_default_branch_and_needs_the_key() -> None:
    """The reviewed settings are used, and a missing key stops the run before the checkout, which
    would otherwise fall back to the workflow's own token."""
    publish = jobs()["publish"]
    assert workflow().count("ref: ${{ github.event.repository.default_branch }}") == 2
    assert "ssh-key: ${{ secrets.VIDHI_METRICS_KEY }}" in publish
    assert publish.index('if [ -z "$KEY" ]') < publish.index("actions/checkout")
    ran = shell_lines(workflow())
    assert any("harness-metrics" in line for line in ran)
    assert not [line for line in ran if "${{" in line]


@pytest.mark.spec010_AC11
def test_the_workflow_runs_the_stamped_version_after_the_health_check() -> None:
    """The project's version pins are checked before anything is read."""
    text = workflow()
    assert len(re.findall(r"repository: rsoman/vidhi-ai\s+ref: v\d+\.\d+\.\d+", text)) == 2
    assert text.index("harness-doctor") < text.index("harness-metrics")


@pytest.mark.spec010_AC5
def test_publishing_needs_no_installed_package(tmp_path: Path) -> None:
    """The publish command runs on a bare Python, with no third-party package to import."""
    origin, work = tmp_path / "origin.git", tmp_path / "work"
    origin.mkdir()
    git(origin, "init", "-q", "--bare", "-b", "main")
    work.mkdir()
    git(work, "init", "-q", "-b", "main")
    git(work, "remote", "add", "origin", str(origin))
    folder = work / ".harness" / "metrics"
    folder.mkdir(parents=True)
    (folder / "prs.csv").write_text("number\n1\n2\n", "utf-8", newline="\n")
    (folder / "export.jsonl").write_text("", "utf-8")
    summary = tmp_path / "summary.md"
    command = [sys.executable, "-S", "-P", "-m", "vidhi.cli.metrics_publish"]
    command += ["--branch", "vidhi-metrics", "--summary", str(summary)]
    environment = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    done = subprocess.run(
        command, cwd=work, env=environment, capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, done.stderr
    assert git(origin, "log", "-1", "--format=%s", "vidhi-metrics").endswith(": 2 PRs")
    assert "Published to vidhi-metrics." in summary.read_text("utf-8")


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
        "ssh-keygen -t ed25519 -C vidhi-metrics",
        "gh repo deploy-key add",
        "gh secret set VIDHI_METRICS_KEY --env vidhi-metrics",
        "60 days",
    ):
        assert needed in guide, needed
    assert '-N ""' not in guide  # Windows PowerShell drops an empty argument
    changelog = (ROOT / "CHANGELOG.md").read_text("utf-8").split("## Unreleased", 1)[1]
    assert "vidhi-metrics.yml" in changelog.split("\n## ", 1)[0]


@pytest.mark.spec010_AC5
@pytest.mark.parametrize("actors", [[], ADMIN_BYPASS])
def test_a_ruleset_that_shuts_out_the_key_is_wrong_and_setup_repairs_it(
    project: Path, actors: list[dict[str, object]]
) -> None:
    """Without deploy keys on the list the run could not push."""
    ruleset = good_metrics_ruleset()
    ruleset["bypass_actors"] = actors
    gh = FakeGh(rulesets={8: ruleset})
    check = metrics_checks(gh, load_project(project))[0]
    assert check.state == "wrong" and "deploy key" in check.detail
    change = metrics_changes(gh, "acme/shop")[0]
    assert not change.done and change.method == "PUT"
    assert apply(gh, change) is None
    assert metrics_checks(gh, load_project(project))[0].state == "ok"


@pytest.mark.spec010_AC5
def test_a_tag_with_the_default_branch_name_is_not_the_branch(project: Path) -> None:
    """A tag policy would give the key to a tag and refuse the branch."""
    gh = FakeGh(environments={"vidhi-metrics": good_environment()})
    gh.environments["vidhi-metrics"]["policies"] = {1: {"name": "main", "type": "tag"}}
    assert metrics_checks(gh, load_project(project))[1].state == "wrong"
    assert not metrics_changes(gh, "acme/shop")[1].done


@pytest.mark.spec010_AC5
@pytest.mark.parametrize(
    "refused",
    [
        "GET repos/acme/shop",
        "GET repos/acme/shop/environments/vidhi-metrics",
        "GET repos/acme/shop/environments/.*/deployment-branch-policies",
    ],
)
def test_a_failed_read_is_not_checked_and_changes_nothing(project: Path, refused: str) -> None:
    """Nothing is guessed about the default branch or the allowed branches."""
    gh = FakeGh(environments={"vidhi-metrics": good_environment()}, refuse={refused: "boom"})
    assert metrics_checks(gh, load_project(project))[1].state == "not checked"
    change = metrics_changes(gh, "acme/shop")[1]
    assert not change.done
    assert apply(gh, change) is not None
    assert [call for call in gh.calls if call[0] != "GET"] == []


@pytest.mark.spec010_AC5
def test_an_environment_keeps_its_reviewers_and_wait_timer(project: Path) -> None:
    """What the project set on the environment is sent back unchanged."""
    environment = good_environment()
    environment["deployment_branch_policy"] = None
    environment["protection_rules"] = [
        {"type": "wait_timer", "wait_timer": 5},
        {
            "type": "required_reviewers",
            "prevent_self_review": True,
            "reviewers": [{"type": "User", "reviewer": {"id": 7}}],
        },
    ]
    gh = FakeGh(environments={"vidhi-metrics": environment})
    assert apply(gh, metrics_changes(gh, "acme/shop")[1]) is None
    (sent,) = [body for method, _, body in gh.calls if method == "PUT"]
    assert sent["wait_timer"] == 5 and sent["prevent_self_review"] is True
    assert sent["reviewers"] == [{"type": "User", "id": 7}]
    check = metrics_checks(gh, load_project(project))[1]
    assert check.state == "wrong" and "approv" in check.detail


@pytest.mark.spec010_AC5
@pytest.mark.parametrize(
    "refused",
    ["GET repos/acme/shop/rules/branches/vidhi-metrics", "GET repos/acme/shop/rulesets/8"],
)
def test_unread_branch_rules_are_never_overwritten(project: Path, refused: str) -> None:
    """A rule the owner added must not be lost because a read failed."""
    ruleset = good_metrics_ruleset()
    ruleset["rules"].append({"type": "required_signatures"})
    gh = FakeGh(rulesets={8: ruleset}, refuse={refused: "boom"})
    change = metrics_changes(gh, "acme/shop")[0]
    assert not change.done
    assert apply(gh, change) is not None
    assert [call for call in gh.calls if call[0] != "GET"] == []


@pytest.mark.spec010_AC5
def test_a_hidden_bypass_list_is_not_checked(project: Path) -> None:
    """GitHub leaves the list out for someone who cannot edit the ruleset."""
    ruleset = good_metrics_ruleset()
    del ruleset["bypass_actors"]
    gh = FakeGh(rulesets={8: ruleset})
    assert metrics_checks(gh, load_project(project))[0].state == "not checked"


@pytest.mark.spec010_AC5
@pytest.mark.parametrize("rule", ["required_signatures", "pull_request", "required_status_checks"])
def test_another_rule_that_refuses_the_push_is_reported(project: Path, rule: str) -> None:
    """A ruleset that deploy keys cannot bypass stops the run's unsigned, direct push."""
    other = good_metrics_ruleset()
    other["name"], other["bypass_actors"] = "all branches", ADMIN_BYPASS
    other["rules"] = [{"type": rule}]
    gh = FakeGh(rulesets={8: good_metrics_ruleset(), 9: other})
    check = metrics_checks(gh, load_project(project))[0]
    assert check.state == "wrong" and "ruleset 9" in check.detail


@pytest.mark.spec010_AC5
def test_required_reviewers_are_explained_by_setup_and_the_health_check(project: Path) -> None:
    """Both say what to remove and where, since setup keeps the reviewers."""
    environment = good_environment()
    environment["protection_rules"] = [{"type": "required_reviewers", "reviewers": []}]
    gh = FakeGh(environments={"vidhi-metrics": environment})
    check = metrics_checks(gh, load_project(project))[1]
    change = metrics_changes(gh, "acme/shop")[1]
    for text in (check.detail, change.today):
        assert "Settings > Environments" in text, text


@pytest.mark.spec010_AC2
def test_the_publish_job_receives_both_files_from_the_collect_job() -> None:
    """It waits for that job, takes the same artifact into the folder the command reads, and
    finds vidhi's code."""
    collect, publish = jobs()["collect"], jobs()["publish"]
    assert re.search(r"(?m)^    needs: collect$", publish)
    upload = collect.split("actions/upload-artifact", 1)[1]
    download = publish.split("actions/download-artifact", 1)[1]
    names = [re.search(r"name: (vidhi-metrics-.+)", part) for part in (upload, download)]
    assert names[0] and names[1] and names[0].group(1) == names[1].group(1)
    for name in ("prs.csv", "export.jsonl"):
        assert f".harness/metrics/{name}" in upload
    assert re.search(r"(?m)^          path: \.harness/metrics$", download)
    assert 'PYTHONPATH="$RUNNER_TEMP/vidhi/src" python3 -P -m vidhi.cli.metrics_publish' in publish
