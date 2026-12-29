"""A /revise-plan comment has the engineer answer it and revise the plan (spec 043)."""

from pathlib import Path

import pytest

from tests.fakes import BOT, FakeGitHub, with_result
from tests.test_pipeline import Claude as PipelineClaude
from tests.test_pipeline import Hub
from tests.test_review_on_github import _ok
from vidhi.core.context import PrContext
from vidhi.core.guard import decide as guard_decide
from vidhi.core.pipeline import PrState, Trigger, next_move, read_trigger
from vidhi.core.project import Project, load_project
from vidhi.services.gates import GateInput, gate_refusal
from vidhi.services.pipeline import accept
from vidhi.services.run_step import ClaudeRun, run_step

ROOT = Path(__file__).resolve().parent.parent
OWNER = "the-owner"
APPROVERS = frozenset({OWNER})
TRUSTED = frozenset({BOT, OWNER})
ASK = "/revise-plan\nWhy a new module?"


def _record(step: str = "plan") -> str:
    """A finished run record, cut down to the fields the gates read."""
    return f"<!-- harness-run v1 project=example role=engineer step={step} round=1 outcome=ok -->"


def _github(*comments: tuple[str, str]) -> FakeGitHub:
    """A PR with approved criteria and these (author, body) comments."""
    github = FakeGitHub()
    github.post_as(OWNER, "/approve-spec")
    for author, body in comments:
        github.post_as(author, body)
    return github


PLANNED = ((BOT, _record()), (BOT, _record("plan-challenge")), (OWNER, "/approve-plan"))


@pytest.fixture
def project(example_repo: Path) -> Project:
    """The example project from conftest."""
    return load_project(example_repo)


def _refusal(step: str, github: FakeGitHub, project: Project) -> str | None:
    """Why the step may not start on PR 7, or None."""
    context = PrContext(project, github, APPROVERS, TRUSTED)
    return gate_refusal(GateInput(step, context, 7, github.comments(7)))


def _run(step: str, github: FakeGitHub, project: Project, *, ok: bool = True) -> int:
    """Run a step by hand on PR 7 and return its exit code."""

    def claude(command: list[str], env: dict[str, str]) -> str:
        return _ok().stdout if ok else '{"type": "result", "subtype": "error_max_turns"}'

    context = PrContext(project, github, APPROVERS, TRUSTED)
    team = with_result(github, step, claude) if ok and step == "plan" else claude
    return run_step(step, 7, context, ClaudeRun(team)).code


def _replies(github: FakeGitHub, words: str) -> int:
    """How many comments hold these words."""
    return sum(words in c.body for c in github.comments(7))


@pytest.mark.spec043_AC1
def test_the_comment_starts_the_pipeline() -> None:
    event = {
        "action": "created",
        "issue": {"number": 7, "pull_request": {}},
        "comment": {"id": 1, "body": ASK, "user": {"login": OWNER}},
    }
    assert read_trigger("issue_comment", event) is not None
    workflow = (ROOT / ".github" / "workflows" / "step.yml").read_text(encoding="utf-8")
    assert "'/revise-plan'" in workflow


@pytest.mark.spec043_AC1
def test_a_waiting_request_makes_the_next_step_plan() -> None:
    state = PrState(
        spec_approved=True, head="h", plan_posted=True, plan_approved=True, revision_waiting=True
    )
    assert next_move(state).step == "plan"


@pytest.mark.spec043_AC1
@pytest.mark.parametrize(("author", "queued"), [("owner", True), ("someone", False)])
def test_only_an_approvers_request_queues_the_feature(
    example_repo: Path, author: str, queued: bool
) -> None:
    hub = Hub()
    hub.add_issue(1, "ai:pipeline")
    hub.add_pr(2, 1)
    hub.create_comment(2, _record())
    hub.create_comment(2, ASK, author)
    context = PrContext(load_project(example_repo), hub, frozenset({"owner"}), frozenset({BOT}))
    accepted = accept(context, Trigger("gate", 2, hub.comments(2)[-1]))
    assert accepted.queued is queued
    assert PipelineClaude().calls == []


@pytest.mark.spec043_AC2
def test_the_plan_skill_answers_the_lines_under_the_command() -> None:
    text = (ROOT / "skills" / "plan" / "SKILL.md").read_text(encoding="utf-8")
    assert "/revise-plan" in text


@pytest.mark.spec043_AC3
def test_tests_wait_while_a_request_is_unanswered(project: Project) -> None:
    github = _github(*PLANNED, (OWNER, ASK), (OWNER, "/approve-plan"))
    assert "/revise-plan" in str(_refusal("tests", github, project))


@pytest.mark.spec043_AC4
def test_a_revision_needs_a_new_approval(project: Project) -> None:
    plan = "docs/plans/001-greeting.md"
    github = _github(*PLANNED, (OWNER, ASK))
    github.files, github.contents[plan] = [plan], "the plan"
    assert _run("plan", github, project) == 0
    # The run changed the plan's text.
    github.contents[f"{github.head_sha}:{plan}"] = "the plan"
    github.head_sha, github.contents[plan] = "revised", "the revised plan"
    github.post_as(BOT, _record("plan-challenge"))
    assert "/approve-plan" in str(_refusal("tests", github, project))
    github.post_as(OWNER, "/approve-plan")
    assert _refusal("tests", github, project) is None


@pytest.mark.spec043_AC5
@pytest.mark.spec043_AC11
def test_one_run_answers_every_waiting_request(project: Project) -> None:
    github = _github(*PLANNED, (OWNER, ASK), (OWNER, "/revise-plan\nAnd the risk?"))
    assert _run("plan", github, project) == 0
    answered = [c.body for c in github.comments(7) if "harness-command" in c.body]
    assert len(answered) == 1
    assert answered[0].count("harness-command") == 2


@pytest.mark.spec043_AC6
def test_a_run_that_does_not_finish_leaves_the_request_waiting(project: Project) -> None:
    github = _github(*PLANNED, (OWNER, ASK))
    assert _run("plan", github, project, ok=False) == 1
    assert _replies(github, "harness-command") == 0
    assert "/revise-plan" in str(_refusal("tests", github, project))


@pytest.mark.spec043_AC7
@pytest.mark.parametrize(
    ("author", "body"),
    [
        ("someone-else", ASK),
        (BOT, ASK),
        (OWNER, f"{ASK}\n\nGenerated with [Claude Code](x)"),
    ],
)
def test_a_request_from_anyone_else_gets_one_reply(
    project: Project, author: str, body: str
) -> None:
    github = _github(*PLANNED, (author, body))
    _run("tests", github, project)
    _run("tests", github, project)
    assert _replies(github, "Ignored `/revise-plan`") == 1
    assert _refusal("tests", github, project) is None


@pytest.mark.spec043_AC8
def test_a_request_before_any_plan_gets_one_reply(project: Project) -> None:
    github = _github((OWNER, ASK))
    _run("plan", github, project)
    _run("tests", github, project)
    assert _replies(github, "no plan to revise yet") == 1


@pytest.mark.spec043_AC9
def test_a_request_after_the_tests_gets_one_reply(project: Project) -> None:
    github = _github(*PLANNED, (BOT, _record("tests")), (OWNER, ASK))
    _run("tests", github, project)
    _run("tests", github, project)
    assert _replies(github, "can no longer be revised") == 1
    assert _refusal("tests", github, project) is None


@pytest.mark.spec043_AC10
def test_no_role_may_post_the_request(example_repo: Path) -> None:
    decision = guard_decide(
        "engineer",
        "Bash",
        {"command": 'gh pr comment 7 --body "/revise-plan"'},
        load_project(example_repo),
    )
    assert not decision.allowed
