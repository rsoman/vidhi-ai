"""The architecture review's GitHub client, command line, workflow and skill (spec 014)."""

import io
import json
import re
import sys
from pathlib import Path

import httpx
import pytest

from vidhi.adapters.github_architecture import ArchitectureClient
from vidhi.cli import architecture_review as command
from vidhi.core.architecture_review import review_marker
from vidhi.core.commands import OWNER_COMMANDS, RAISE
from vidhi.core.guard import OWNER_COMMAND
from vidhi.services.architecture_review import fail_unfinished, wrong_branch

from .arch_hub import Hub
from .arch_report import GOOD
from .conftest import git, write_settings
from .test_architecture_review import context_for

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "architecture.yml"
CALLER = ROOT / "project-template" / ".github" / "workflows" / "vidhi-architecture.yml"


def client(handler: httpx.MockTransport) -> ArchitectureClient:
    return ArchitectureClient(token="t", repository="acme/example", transport=handler)


def issue_json(number: int, body: str = "b", login: str = "bot[bot]") -> dict[str, object]:
    return {
        "number": number,
        "body": body,
        "user": {"login": login},
        "created_at": "2026-12-16T10:00:00Z",
        "state": "open",
        "labels": [{"name": "ai:architecture-review"}],
        "title": "t",
    }


def test_labeled_issues_skip_prs_and_come_newest_first() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["labels"] == "ai:architecture-review"
        assert request.url.params["state"] == "all"
        return httpx.Response(
            200, json=[issue_json(3), {**issue_json(9), "pull_request": {}}, issue_json(5)]
        )

    found = client(httpx.MockTransport(handler)).labeled_issues("ai:architecture-review", "all")
    assert [i.number for i in found] == [5, 3]
    assert found[0].author == "bot[bot]"


def test_an_update_closes_as_not_planned_and_masks_secrets() -> None:
    sent: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={})

    client(httpx.MockTransport(handler)).update_issue(4, body="token ghp_" + "a" * 36, close=True)
    assert sent[0]["state"] == "closed"
    assert sent[0]["state_reason"] == "not_planned"
    assert "ghp_" + "a" * 36 not in str(sent[0]["body"])


@pytest.mark.spec014_AC4
def test_only_prs_merged_into_the_default_branch_count() -> None:
    def pull(number: int, base: str, at: str | None) -> dict[str, object]:
        return {
            "number": number,
            "merged_at": at,
            "updated_at": at or "2026-12-16T09:30:00Z",
            "base": {"ref": base},
        }

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/repos/acme/example":
            return httpx.Response(200, json={"default_branch": "main"})
        return httpx.Response(
            200,
            json=[
                pull(1, "main", "2026-12-16T09:00:00Z"),
                pull(2, "main", None),
                pull(3, "release", "2026-12-16T09:10:00Z"),
                pull(4, "main", "2026-12-15T09:00:00Z"),
            ],
        )

    found = client(httpx.MockTransport(handler)).merged_pulls_since("2026-12-16T00:00:00Z")
    assert [p.number for p in found] == [1]


@pytest.mark.spec014_AC4
def test_no_release_yet_is_none_and_a_release_gives_its_time() -> None:
    gone = httpx.MockTransport(lambda request: httpx.Response(404, json={}))
    assert client(gone).latest_release_time() is None
    there = httpx.MockTransport(
        lambda request: httpx.Response(200, json={"published_at": "2026-12-01T00:00:00Z"})
    )
    assert client(there).latest_release_time() == "2026-12-01T00:00:00Z"


@pytest.mark.spec014_AC1
def test_a_review_starts_only_from_the_default_branch() -> None:
    assert wrong_branch("main", "main") is None
    assert "default branch" in (wrong_branch("evil", "main") or "")
    assert wrong_branch("main", "") is not None


@pytest.mark.spec014_AC17
def test_the_clean_up_closes_a_review_that_is_still_running_and_leaves_a_finished_one(
    tmp_path: Path,
) -> None:
    write_settings(tmp_path)
    hub = Hub()
    context = context_for(tmp_path, hub)
    running = hub.add_report(review_marker("example", "running"))
    done = hub.add_report(review_marker("example", "complete") + "\n" + GOOD)
    fail_unfinished(context, running, "it died")
    fail_unfinished(context, done, "it died")
    assert "did not finish" in hub.issues[running].body
    assert hub.issues[running].state == "closed"
    assert hub.issues[done].state == "open"


@pytest.mark.spec014_AC15
def test_no_role_can_post_the_raise_command() -> None:
    assert OWNER_COMMAND.search("/raise A2")
    assert OWNER_COMMAND.search('gh issue comment 5 --body "/raise A1 A2"')
    assert RAISE.word == "/raise"


def run_command(monkeypatch: pytest.MonkeyPatch, *args: str) -> int:
    monkeypatch.setattr(sys, "argv", ["harness-architecture-review", *args])
    with pytest.raises(SystemExit) as stop:
        command.main()
    return int(stop.value.code or 0)


def test_the_files_command_lists_the_source_files(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (git_repo / "a.py").write_text("x = 1\n", encoding="utf-8")
    (git_repo / "notes.md").write_text("hi\n", encoding="utf-8")
    git(git_repo, "add", "a.py", "notes.md")
    monkeypatch.chdir(git_repo)
    assert run_command(monkeypatch, "files") == 0
    assert capsys.readouterr().out.split() == ["a.py"]


@pytest.mark.spec014_AC1
def test_start_is_refused_off_the_default_branch_before_anything_else(
    example_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(example_repo)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("GITHUB_REF_NAME", "feature")
    monkeypatch.setenv("VIDHI_DEFAULT_BRANCH", "main")
    assert run_command(monkeypatch, "start") == 1
    assert "default branch" in capsys.readouterr().err


def test_a_draft_is_read_from_standard_input_and_needs_an_issue_number(
    example_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(example_repo)
    monkeypatch.setattr(sys, "stdin", io.StringIO(GOOD))
    assert run_command(monkeypatch, "draft") == 2


def test_without_a_token_the_command_says_what_to_set(
    example_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    write_settings(example_repo)
    monkeypatch.chdir(example_repo)
    for name in ("GH_TOKEN", "VIDHI_AGENT_TOKEN", "GITHUB_REPOSITORY"):
        monkeypatch.delenv(name, raising=False)
    assert run_command(monkeypatch, "remind", "--pr", "3") == 2
    assert "GH_TOKEN" in capsys.readouterr().err


def workflow_text() -> str:
    return WORKFLOW.read_text(encoding="utf-8")


@pytest.mark.spec014_AC1
def test_the_workflow_refuses_other_branches_before_it_uses_the_agent_key() -> None:
    text = workflow_text()
    assert text.index("Only the default branch") < text.index("create-github-app-token")
    assert "github.event_name == 'workflow_dispatch'" in text


@pytest.mark.spec014_AC17
def test_a_cleanup_job_closes_a_review_that_died() -> None:
    text = workflow_text()
    assert "cleanup:" in text
    assert "harness-architecture-review unfinished" in text


def test_the_reminder_job_never_checks_out_the_pull_request() -> None:
    text = workflow_text()
    assert "pull_request_target" in text
    assert "github.event.pull_request.head" not in text
    assert "github.head_ref" not in text
    for block in re.findall(r"uses: actions/checkout@v7\n\s+with:\n((?:\s+.+\n)+?)\s*-", text):
        assert "pull_request" not in block


@pytest.mark.spec014_AC3
def test_event_values_reach_the_shell_only_through_env() -> None:
    for line in workflow_text().splitlines():
        stripped = line.strip()
        if stripped.startswith(("run:", "uvx", "npm", "uv ")) or stripped.startswith("if [ "):
            assert "${{" not in line, line


def test_the_caller_holds_triggers_and_no_logic() -> None:
    text = CALLER.read_text(encoding="utf-8")
    assert "uses: rsoman/vidhi-ai/.github/workflows/architecture.yml@v" in text
    assert "workflow_dispatch:" in text
    assert "issue_comment:" in text
    assert "pull_request_target:" in text
    assert "run:" not in text


@pytest.mark.spec014_AC2
def test_the_skill_posts_through_the_harness_and_leaves_files_alone() -> None:
    text = (ROOT / "skills" / "architecture-review" / "SKILL.md").read_text(encoding="utf-8")
    assert "harness-architecture-review draft" in text
    assert "never with `gh issue comment`" in text
    assert "You change no file" in text
    assert "Files read" in text


def test_the_raise_command_is_listed_once_in_the_owner_command_table() -> None:
    assert [c.word for c in OWNER_COMMANDS].count("/raise") == 1


@pytest.mark.spec014_AC4
def test_the_reminder_token_can_read_releases_on_a_private_repository() -> None:
    text = workflow_text()
    remind = text[text.index("  remind:") :]
    assert "permission-contents: read" in remind


@pytest.mark.spec014_AC4
def test_the_reminder_token_can_comment_on_a_pull_request() -> None:
    """The reminder is a comment on a PR, and GitHub refuses one (403) from an App token without
    pull-requests write, even with issues write (seen on vidhi-ai, 2026-12-21)."""
    text = workflow_text()
    # The remind job's own lines: from its name to the next job's name, or to the end.
    start = text.index("  remind:") + len("  remind:")
    following = re.search(r"(?m)^  [a-z-]+:$", text[start:])
    remind = text[start : start + following.start()] if following else text[start:]
    assert "permission-pull-requests: write" in remind


@pytest.mark.spec014_AC7
def test_the_review_token_can_read_check_results() -> None:
    text = workflow_text()
    assert "permission-checks: read" in text
    assert "check-runs" in (ROOT / "skills" / "architecture-review" / "SKILL.md").read_text("utf-8")


@pytest.mark.spec014_AC5
def test_draft_finds_the_repository_in_the_agents_minimal_environment(
    example_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Inside the agent's run only GH_TOKEN reaches the command, not GITHUB_REPOSITORY."""
    seen: list[str] = []

    class Spy(ArchitectureClient):
        def issue(self, number: int) -> object:  # type: ignore[override]
            seen.append(self.repository)
            raise command.GitHubError("stop here")

    monkeypatch.chdir(example_repo)
    monkeypatch.setattr(command, "ArchitectureClient", Spy)
    monkeypatch.delenv("GITHUB_REPOSITORY", raising=False)
    monkeypatch.setenv("GH_TOKEN", "t")
    monkeypatch.setattr(sys, "stdin", io.StringIO(GOOD))
    assert run_command(monkeypatch, "draft", "5") == 1
    assert seen == ["acme/example"]


@pytest.mark.spec014_AC5
def test_the_architecture_rule_and_the_review_both_ask_for_early_and_helpful_failures() -> None:
    """A failure should be caught as early as possible and say what failed, where and how to fix
    it; the review checks the code for it."""
    rule = (ROOT / "rules" / "core" / "architecture.md").read_text(encoding="utf-8")
    assert "Fail early" in rule
    assert "what failed" in rule
    skill = (ROOT / "skills" / "architecture-review" / "SKILL.md").read_text(encoding="utf-8")
    assert "fail early" in skill.lower()
    lead = (ROOT / "rules" / "roles" / "lead-engineer.md").read_text(encoding="utf-8")
    assert "fail early" in lead.lower()


@pytest.mark.spec030_AC4
def test_the_skill_says_mixed_is_yes_or_no_with_an_example_row() -> None:
    text = (ROOT / "skills" / "architecture-review" / "SKILL.md").read_text(encoding="utf-8")
    assert "only yes or no" in text
    assert "| src/billing/ | Works out invoices | services | no |" in text
