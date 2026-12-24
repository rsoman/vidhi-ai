"""Starting an architecture review, end to end against an in-memory GitHub and a stand-in for
Claude (spec 014)."""

import json
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from vidhi.adapters.claude_cli import ClaudeOutput
from vidhi.core.architecture_review import DRAFT_MARKER, REFUSED_HEADING, review_marker
from vidhi.core.claude_sign_in import BOTH
from vidhi.core.context import PrContext
from vidhi.core.project import ProjectConfigError, load_project
from vidhi.core.run_record import read_run_records
from vidhi.core.steps import STEP_ROLES
from vidhi.services import sign_in
from vidhi.services.architecture_review import post_draft, start_review
from vidhi.services.run_step import ClaudeRun

from .arch_hub import OWNER, Hub
from .arch_report import GOOD, replace
from .conftest import git, write_settings
from .fakes import BOT


@dataclass
class Reviewer:
    """A stand-in for Claude: posts one draft on the report issue the way the draft command would,
    and may leave a file behind."""

    hub: Hub
    repo: Path
    draft: str | None = GOOD
    subtype: str = "success"
    dirty: bool = False
    commit: bool = False
    prompts: list[str] = field(default_factory=list[str])

    def __call__(self, command: list[str], env: dict[str, str]) -> str:
        prompt = command[2]
        self.prompts.append(prompt)
        number = int(prompt.split()[-1])
        if self.draft is not None:
            marker = DRAFT_MARKER.format(project="example")
            self.hub.create_comment(number, f"{marker}\n{self.draft}")
        if self.dirty:
            (self.repo / "src" / "a.py").write_text("changed = 1\n", encoding="utf-8")
        if self.commit:
            git(self.repo, "commit", "-q", "--allow-empty", "-m", "sneaky")
        result: dict[str, object] = {"type": "result", "subtype": self.subtype, "result": "done"}
        if self.subtype != "success":
            result["is_error"] = True
        return ClaudeOutput(json.dumps(result)).stdout


@pytest.fixture
def hub() -> Hub:
    return Hub()


@pytest.fixture
def repo(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory
) -> Path:
    # Transcripts go outside the checkout, as on a runner; inside it they would look like changes.
    monkeypatch.setenv("VIDHI_TRANSCRIPTS_DIR", str(tmp_path_factory.mktemp("transcripts")))
    (git_repo / "src").mkdir()
    for name in ("a.py", "b.py", "c.ts"):
        (git_repo / "src" / name).write_text("x = 1\n", encoding="utf-8")
    (git_repo / "docs" / "system").mkdir(parents=True)
    (git_repo / "docs" / "system" / "architecture.md").write_text("# Architecture\n", "utf-8")
    git(git_repo, "add", "src", "docs")
    git(git_repo, "commit", "-q", "-m", "code")
    return git_repo


def context_for(
    repo: Path, hub: Hub, approvers: frozenset[str] = frozenset({OWNER})
) -> PrContext[Hub]:
    return PrContext(load_project(repo), hub, approvers, frozenset({OWNER, BOT}))


def start(repo: Path, hub: Hub, reviewer: Reviewer, actor: str = OWNER) -> tuple[int, str, str]:
    outcome = start_review(
        context_for(repo, hub), ClaudeRun(reviewer, repo=repo), actor=actor, repo=repo
    )
    return outcome.code, outcome.stdout, outcome.stderr


def report_issue(hub: Hub) -> int:
    (number,) = hub.issues
    return number


@pytest.mark.spec014_AC1
def test_a_person_who_is_not_an_approver_is_refused_and_nothing_is_created(
    repo: Path, hub: Hub
) -> None:
    reviewer = Reviewer(hub, repo)
    code, _, err = start(repo, hub, reviewer, actor="stranger")
    assert code == 1
    assert "Only approvers can start an architecture review" in err
    assert hub.issues == {}
    assert reviewer.prompts == []


@pytest.mark.spec014_AC1
def test_with_no_approver_named_nobody_can_start_one(repo: Path, hub: Hub) -> None:
    outcome = start_review(
        context_for(repo, hub, frozenset()),
        ClaudeRun(Reviewer(hub, repo), repo=repo),
        actor=OWNER,
        repo=repo,
    )
    assert outcome.code == 1
    assert hub.issues == {}


@pytest.mark.spec014_AC1
@pytest.mark.spec014_AC2
def test_an_approver_starts_it_and_the_lead_engineer_runs_the_step_on_the_report_issue(
    repo: Path, hub: Hub
) -> None:
    reviewer = Reviewer(hub, repo)
    code, out, _ = start(repo, hub, reviewer)
    number = report_issue(hub)
    assert code == 0
    assert reviewer.prompts == [f"/vidhi:architecture-review {number}"]
    assert STEP_ROLES["architecture-review"] == "lead-engineer"
    assert f"#{number}" in out


@pytest.mark.spec014_AC9
@pytest.mark.spec014_AC10
@pytest.mark.spec014_AC11
def test_a_complete_report_becomes_the_issue_body_and_the_draft_comment_goes(
    repo: Path, hub: Hub
) -> None:
    start(repo, hub, Reviewer(hub, repo))
    issue = hub.issues[report_issue(hub)]
    assert issue.body.startswith(review_marker("example", "complete", files=3))
    assert "## Verdict" in issue.body
    assert issue.state == "open"
    assert "harness-architecture-report" not in "".join(c.body for c in hub.comments(issue.number))
    assert issue.labels == ("ai:architecture-review",)


@pytest.mark.spec014_AC3
def test_the_review_writes_only_the_report_issue_and_its_comments(repo: Path, hub: Hub) -> None:
    start(repo, hub, Reviewer(hub, repo))
    assert len(hub.issues) == 1  # no label, status, review decision or ready mark: Hub raises


@pytest.mark.spec014_AC3
@pytest.mark.spec014_AC17
def test_a_review_that_changed_a_file_is_unfinished(repo: Path, hub: Hub) -> None:
    code, _, err = start(repo, hub, Reviewer(hub, repo, dirty=True))
    issue = hub.issues[report_issue(hub)]
    assert code == 1
    assert "changed files" in err
    assert "did not finish" in issue.body
    assert "## Findings" not in issue.body
    assert issue.state == "closed"


@pytest.mark.spec014_AC3
def test_a_review_that_made_a_commit_is_unfinished(repo: Path, hub: Hub) -> None:
    code, _, err = start(repo, hub, Reviewer(hub, repo, commit=True))
    assert code == 1
    assert "commit" in err


@pytest.mark.spec014_AC16
def test_the_run_record_with_cost_and_time_is_on_the_report_issue(repo: Path, hub: Hub) -> None:
    start(repo, hub, Reviewer(hub, repo))
    number = report_issue(hub)
    records = read_run_records(hub.comments(number), project="example", trusted=frozenset({BOT}))
    assert [r.fields["step"] for r in records] == ["architecture-review"]
    assert records[0].fields["role"] == "lead-engineer"


@pytest.mark.spec014_AC17
@pytest.mark.spec032_AC1
@pytest.mark.parametrize(
    ("reviewer_args", "reason"),
    [
        ({"subtype": "error_max_turns"}, "did not finish"),
        ({"draft": None}, "no report"),
        ({"draft": "## Verdict\nFine.\n"}, "incomplete"),
    ],
)
def test_a_review_that_fails_posts_no_partial_report(
    repo: Path, hub: Hub, reviewer_args: dict[str, object], reason: str
) -> None:
    code, _, err = start(repo, hub, Reviewer(hub, repo, **reviewer_args))  # type: ignore[arg-type]
    issue = hub.issues[report_issue(hub)]
    assert code == 1
    assert reason in err
    assert "did not finish" in issue.body
    assert "state=unfinished" in issue.body
    # A refused report may follow under its own heading (spec 032), never as the report itself.
    assert "## Verdict" not in issue.body.split(REFUSED_HEADING, 1)[0]
    assert issue.state == "closed"
    assert "harness-architecture-report" not in "".join(c.body for c in hub.comments(issue.number))


@pytest.mark.spec014_AC17
def test_an_unfinished_review_is_not_the_last_review(repo: Path, hub: Hub) -> None:
    start(repo, hub, Reviewer(hub, repo, draft=None))
    start(repo, hub, Reviewer(hub, repo))
    newest = max(hub.issues)
    assert "previous=" not in hub.issues[newest].body.splitlines()[0]


@pytest.mark.spec014_AC8
def test_a_report_that_misstates_the_file_count_is_unfinished(repo: Path, hub: Hub) -> None:
    draft = replace(GOOD, "Read 3 of 3", "Read 9 of 9")
    code, _, err = start(repo, hub, Reviewer(hub, repo, draft=draft))
    assert code == 1
    assert "has 3" in err


@pytest.mark.spec014_AC11
def test_a_finding_without_evidence_is_left_out_and_the_report_says_so(
    repo: Path, hub: Hub
) -> None:
    draft = replace(
        GOOD, "- Evidence: the same subprocess call appears in both files", "- Evidence:"
    )
    code, _, _ = start(repo, hub, Reviewer(hub, repo, draft=draft))
    body = hub.issues[report_issue(hub)].body
    assert code == 0
    assert "### A2" not in body
    assert "Left out for giving no evidence: A2." in body


@pytest.mark.spec014_AC6
def test_a_project_without_an_architecture_page_is_still_reviewed(repo: Path, hub: Hub) -> None:
    git(repo, "rm", "-q", "docs/system/architecture.md")
    git(repo, "commit", "-q", "-m", "no page")
    code, _, err = start(repo, hub, Reviewer(hub, repo))
    assert code == 1
    assert "Missing architecture page" in err
    first = replace(
        GOOD, "### A1: Environment read in a service", "### A1: Missing architecture page"
    )
    drafted = first + "\n## Draft architecture page\nLayers: entry, services.\n"
    hub.issues.clear()
    code, _, _ = start(repo, hub, Reviewer(hub, repo, draft=drafted))
    assert code == 0


@pytest.mark.spec014_AC13
def test_the_second_review_must_account_for_the_first_ones_findings(repo: Path, hub: Hub) -> None:
    hub.add_report(review_marker("example", "complete", files=3) + "\n" + GOOD)
    code, _, err = start(repo, hub, Reviewer(hub, repo))
    assert code == 1
    assert "Since the last review" in err
    since = "\n## Since the last review\n- A1: fixed\n- A2: still open\n"
    again = replace(GOOD + since, "Status: new", "Status: still open (was #41 A2)")
    code, _, _ = start(repo, hub, Reviewer(hub, repo, draft=again))
    newest = hub.issues[max(hub.issues)]
    assert code == 0
    assert "previous=41" in newest.body.splitlines()[0]


@pytest.mark.spec014_AC13
def test_a_report_someone_else_wrote_is_not_the_last_review(repo: Path, hub: Hub) -> None:
    hub.add_report(review_marker("example", "complete") + "\n" + GOOD, author="stranger")
    code, _, _ = start(repo, hub, Reviewer(hub, repo))
    assert code == 0


@pytest.mark.spec014_AC5
def test_the_issue_tells_the_reviewer_the_files_the_page_and_the_earlier_report(
    repo: Path, hub: Hub
) -> None:
    seen: list[str] = []

    class Peek(Reviewer):
        def __call__(self, command: list[str], env: dict[str, str]) -> str:
            seen.append(self.hub.issues[int(command[2].split()[-1])].body)
            return super().__call__(command, env)

    start(repo, hub, Peek(hub, repo))
    assert "files=3" in seen[0]
    assert "docs/system/architecture.md" in seen[0]


def test_a_draft_is_posted_only_on_a_running_report_issue(repo: Path, hub: Hub) -> None:
    context = context_for(repo, hub)
    number = hub.add_report(review_marker("example", "running") + "\nrunning")
    assert post_draft(context, number, GOOD).code == 0
    assert hub.comments(number)[-1].body.startswith("<!-- harness-architecture-report v1")
    done = hub.add_report(review_marker("example", "complete") + "\n" + GOOD)
    assert post_draft(context, done, GOOD).code == 1
    foreign = hub.add_report(review_marker("example", "running"), author="stranger")
    assert post_draft(context, foreign, GOOD).code == 1


def test_the_settings_name_the_page(tmp_path: Path) -> None:
    write_settings(tmp_path, '\n[architecture-review]\npage = "docs/arch.md"\n')
    assert load_project(tmp_path).architecture_page == "docs/arch.md"
    write_settings(tmp_path)
    assert load_project(tmp_path).architecture_page == "docs/system/architecture.md"
    write_settings(tmp_path, '\n[architecture-review]\npage = ""\n')
    with pytest.raises(ProjectConfigError, match="page"):
        load_project(tmp_path)


@pytest.mark.spec014_AC17
def test_the_report_is_written_before_the_draft_is_deleted(repo: Path, hub: Hub) -> None:
    order: list[str] = []
    real_update, real_delete = hub.update_issue, hub.delete_comment
    hub.update_issue = lambda *a, **k: (order.append("update"), real_update(*a, **k))[1]  # type: ignore[method-assign]
    hub.delete_comment = lambda cid: (order.append("delete"), real_delete(cid))[1]  # type: ignore[method-assign]
    start(repo, hub, Reviewer(hub, repo))
    assert order == ["update", "delete"]


@pytest.mark.spec014_AC17
def test_a_report_too_long_for_a_github_issue_is_unfinished(repo: Path, hub: Hub) -> None:
    draft = GOOD + "\n## Draft architecture page\n" + "x" * 70000
    code, _, err = start(repo, hub, Reviewer(hub, repo, draft=draft))
    assert code == 1
    assert "too long" in err


@pytest.mark.spec014_AC9
def test_the_report_cannot_notify_anyone(repo: Path, hub: Hub) -> None:
    draft = replace(
        GOOD, "The codebase is mostly sound.", "Ask @victim, the codebase is mostly sound."
    )
    code, _, _ = start(repo, hub, Reviewer(hub, repo, draft=draft))
    assert code == 0
    assert "@victim" not in hub.issues[report_issue(hub)].body


@pytest.mark.spec014_AC14
def test_the_review_sets_no_status_label_or_review_decision(repo: Path, hub: Hub) -> None:
    # Hub raises on add_labels, remove_label, create_status and mark_ready, so a pass proves it.
    code, _, _ = start(repo, hub, Reviewer(hub, repo))
    assert code == 0


def test_the_running_issue_names_the_repository(repo: Path, hub: Hub) -> None:
    seen: list[str] = []

    class Peek(Reviewer):
        def __call__(self, command: list[str], env: dict[str, str]) -> str:
            seen.append(self.hub.issues[int(command[2].split()[-1])].body)
            return super().__call__(command, env)

    start(repo, hub, Peek(hub, repo))
    assert "acme/example" in seen[0]


@pytest.mark.spec027_AC4
def test_a_review_that_ended_without_a_report_shows_the_teams_last_message(
    repo: Path, hub: Hub
) -> None:
    """The shape of a run that stopped early on GitHub: Claude ended normally, but no draft."""
    code, _, err = start(repo, hub, Reviewer(hub, repo, draft=None))
    assert code == 1
    assert "The team's last message:\ndone" in err


@pytest.mark.spec027_AC4
def test_a_review_that_failed_shows_the_teams_last_message_once(repo: Path, hub: Hub) -> None:
    code, _, err = start(repo, hub, Reviewer(hub, repo, subtype="error_max_turns"))
    assert code == 1
    assert err.count("The team's last message:") == 1


@pytest.mark.spec030_AC6
def test_a_refused_report_lists_its_problems_one_per_line(repo: Path, hub: Hub) -> None:
    broken = GOOD.replace("## Verdict", "## Summary").replace("| yes |", "| partly |")
    code, _, _ = start(repo, hub, Reviewer(hub, repo, draft=broken))
    body = hub.issues[report_issue(hub)].body
    problem_lines = [line for line in body.splitlines() if line.startswith("- ")]
    assert code == 1
    assert len(problem_lines) >= 2


def test_with_both_sign_ins_no_report_issue_is_opened(
    repo: Path, hub: Hub, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    code, _out, err = start(repo, hub, Reviewer(hub, repo))
    assert code == 1
    assert BOTH in err
    assert hub.issues == {}


def test_the_architecture_review_asks_for_the_sign_in_once(
    repo: Path, hub: Hub, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[int] = []
    monkeypatch.setattr(sign_in, "SAVED", lambda environ: asked.append(1) or "none")
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.delenv("CLAUDE_CODE_OAUTH_TOKEN")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    code, _out, _err = start(repo, hub, Reviewer(hub, repo))
    assert code == 0
    assert len(asked) == 1


def test_a_report_too_long_only_for_its_plain_words_is_published_without_them(
    repo: Path, hub: Hub
) -> None:
    words = "- What should happen: " + "w" * 70000 + "\n"
    draft = GOOD.replace("- Impact:", words + "- Impact:", 1)
    code, _, err = start(repo, hub, Reviewer(hub, repo, draft=draft))
    assert (code, err) == (0, "")
    body = hub.issue(report_issue(hub)).body
    assert "w" * 100 not in body and "- Impact:" in body
