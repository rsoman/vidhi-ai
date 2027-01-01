"""The owner reads and approves the implementation plan before tests are written (spec 012).

GitHub is FakeGitHub and Claude is a stand-in; the plan step's checks run on a real git
repository. The skill texts are read as files, since they carry the team's instructions.
"""

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from tests.conftest import git, plan_opening
from tests.fakes import BOT, FakeGitHub, with_result
from tests.test_review_on_github import _ok
from vidhi.core.context import PrContext
from vidhi.core.github import LabelEvent
from vidhi.core.guard import decide as guard_decide
from vidhi.core.pipeline import PrState, next_move, read_trigger
from vidhi.core.plan_gate import acs_without_test, plan_state, review_needed
from vidhi.core.project import Project, load_project
from vidhi.core.steps import STEP_ROLES
from vidhi.services.gates import GateInput, gate_refusal
from vidhi.services.run_step import ClaudeRun, run_step

ROOT = Path(__file__).resolve().parent.parent
OWNER = "the-owner"
APPROVERS = frozenset({OWNER})
TRUSTED = frozenset({BOT, OWNER})
APPROVE = "/approve-plan"
SPEC = "specs/001-greeting.md"
PLAN = "docs/plans/001-greeting.md"
SPEC_TEXT = """# 001: Greeting

- **Status:** approved
- **Plan review:** needed

## Acceptance criteria

- **AC1** The user sees a greeting.
- **AC2** An empty name shows an error.
- **AC3** The wording is friendly. Not testable by a scenario: judged in review.
"""
SMALL = SPEC_TEXT.replace("**Plan review:** needed", "**Plan review:** not needed")
PLAN_TEXT = (
    "# Plan 001\n\n" + plan_opening() + "## Promises\n\n1. One function greets.\n\n"
    "## Changes\n\nOne function.\n\n## Tests\n\n"
    "- AC1, Promise 1: greets by name.\n- AC2: rejects an empty name.\n"
)


def _record(step: str = "plan", outcome: str = "ok") -> str:
    """A run record as harness-step posts it, cut down to the fields the gates read."""
    return (
        f"<!-- harness-run v1 project=example role=engineer step={step} round=1 "
        f"outcome={outcome} -->"
    )


def _challenge() -> str:
    """The run record of the lead engineer's reading of the plan."""
    return _record("plan-challenge")


def _github(*comments: tuple[str, str], spec: str | None = SPEC_TEXT) -> FakeGitHub:
    """A PR with an approved spec and these (author, body) comments after the approval."""
    github = FakeGitHub(files=[SPEC])
    if spec is not None:
        github.contents[SPEC] = spec
    github.post_as(OWNER, "/approve-spec")
    for author, body in comments:
        github.post_as(author, body)
    return github


@pytest.fixture
def project(example_repo: Path) -> Project:
    """The example project from conftest."""
    return load_project(example_repo)


def _refusal(step: str, github: FakeGitHub, project: Project) -> str | None:
    """Why the step may not start on PR 7, or None."""
    context = PrContext(project, github, APPROVERS, TRUSTED)
    return gate_refusal(GateInput(step, context, 7, github.comments(7)))


def _bodies(github: FakeGitHub) -> str:
    """Every comment on the PR as one text."""
    return "\n".join(c.body for c in github.comments(7))


# AC1: planning is its own step ------------------------------------------------------------------


@pytest.mark.spec012_AC1
def test_the_engineer_runs_the_plan_step() -> None:
    assert STEP_ROLES["plan"] == "engineer"


@pytest.mark.spec012_AC1
def test_the_plan_step_waits_for_the_spec_approval(project: Project) -> None:
    github = FakeGitHub(files=[SPEC])
    assert "/approve-spec" in str(_refusal("plan", github, project))


@pytest.mark.spec012_AC1
def test_the_plan_step_waits_for_the_design_approval_on_screens(project: Project) -> None:
    github = _github()
    github.labels.append("screens")
    github.events.append(LabelEvent("labeled", "screens", OWNER))
    assert "design" in str(_refusal("plan", github, project))


@pytest.mark.spec012_AC1
def test_the_plan_step_starts_once_approved(project: Project) -> None:
    assert _refusal("plan", _github(), project) is None


# AC7 to AC9 and AC11, AC12: the tests step's gate -----------------------------------------------


@pytest.mark.spec012_AC7
def test_tests_wait_for_a_plan(project: Project) -> None:
    refusal = str(_refusal("tests", _github(), project))
    assert "No plan" in refusal


@pytest.mark.spec012_AC7
def test_tests_wait_for_the_plan_approval(project: Project) -> None:
    refusal = str(_refusal("tests", _github((BOT, _record()), (BOT, _challenge())), project))
    assert APPROVE in refusal


@pytest.mark.spec012_AC7
def test_tests_start_once_the_plan_is_approved(project: Project) -> None:
    github = _github((BOT, _record()), (BOT, _challenge()), (OWNER, APPROVE))
    assert _refusal("tests", github, project) is None


@pytest.mark.spec012_AC8
@pytest.mark.parametrize(
    ("author", "body", "reason"),
    [
        ("someone-else", APPROVE, "not an approver"),
        (BOT, APPROVE, "not an approver"),
        (OWNER, f"{APPROVE}\n\nGenerated with [Claude Code](x)", "posted by Claude"),
    ],
)
def test_an_approval_that_does_not_count_is_named(
    project: Project, author: str, body: str, reason: str
) -> None:
    refusal = str(
        _refusal("tests", _github((BOT, _record()), (BOT, _challenge()), (author, body)), project)
    )
    assert f"ignored {APPROVE} from {author}: {reason}" in refusal


@pytest.mark.spec012_AC8
def test_no_role_may_post_the_approval(example_repo: Path) -> None:
    decision = guard_decide(
        "engineer",
        "Bash",
        {"command": f'gh pr comment 7 --body "{APPROVE}"'},
        load_project(example_repo),
    )
    assert not decision.allowed


@pytest.mark.spec012_AC9
def test_a_revised_plan_needs_a_new_approval(project: Project) -> None:
    github = _github(
        (BOT, _record()),
        (BOT, _challenge()),
        (OWNER, APPROVE),
        (BOT, _record()),
        (BOT, _challenge()),
    )
    assert APPROVE in str(_refusal("tests", github, project))


@pytest.mark.spec012_AC9
def test_a_stopped_plan_run_closes_the_gate_again() -> None:
    github = _github((BOT, _record()), (OWNER, APPROVE), (BOT, _record(outcome="stuck")))
    state = plan_state(github.comments(7), project="example", trusted=TRUSTED, approvers=APPROVERS)
    assert state.approval is None


@pytest.mark.spec012_AC11
def test_a_small_spec_needs_no_approval(project: Project) -> None:
    assert _refusal("tests", _github((BOT, _record()), spec=SMALL), project) is None


@pytest.mark.spec012_AC11
def test_a_small_spec_still_needs_a_plan(project: Project) -> None:
    assert "No plan" in str(_refusal("tests", _github(spec=SMALL), project))


@pytest.mark.spec012_AC12
@pytest.mark.parametrize(
    "specs",
    [
        [],
        [None],
        ["# no line"],
        ["- **Plan review:** needed | not needed (left out, a review is needed)"],
        [SMALL, SPEC_TEXT],
    ],
)
def test_a_spec_that_does_not_say_needs_the_review(specs: list[str | None]) -> None:
    assert review_needed(specs)


@pytest.mark.spec012_AC11
def test_a_spec_marked_not_needed_needs_none() -> None:
    assert not review_needed([SMALL])


# AC10: an approval before any plan ---------------------------------------------------------------


@pytest.mark.spec012_AC10
def test_an_approval_with_no_plan_gets_one_reply(project: Project) -> None:
    github = _github((OWNER, APPROVE))
    context = PrContext(project, github, APPROVERS, TRUSTED)
    for _ in range(2):
        outcome = run_step("tests", 7, context, ClaudeRun(_claude()))
        assert outcome.code == 1
    assert _bodies(github).count("counts for nothing") == 1


# AC15: the approval is recorded ------------------------------------------------------------------


@pytest.mark.spec012_AC15
def test_the_approved_plan_is_pinned_once(project: Project) -> None:
    github = _github((BOT, _record()), (BOT, _challenge()), (OWNER, APPROVE))
    context = PrContext(project, github, APPROVERS, TRUSTED)
    run_step("tests", 7, context, ClaudeRun(_claude()))
    run_step("tests", 7, context, ClaudeRun(_claude()))
    assert _bodies(github).count("harness-plan-pin v1 project=example") == 1
    assert "plan=2 approval=4" in _bodies(github)


# AC3 and AC4: what the plan step may leave behind ------------------------------------------------


def _claude(during: Callable[[], None] | None = None) -> Callable[[list[str], dict[str, str]], str]:
    """A stand-in for Claude that does `during` and finishes normally."""

    def run(command: list[str], env: dict[str, str]) -> str:
        if during is not None:
            during()
        return _ok().stdout

    return run


def _plan_run(repo: Path, files: dict[str, str]) -> tuple[FakeGitHub, int]:
    """Run the plan step on a repository where the engineer commits these files."""
    (repo / "specs").mkdir()
    (repo / SPEC).write_text(SPEC_TEXT, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "Spec")

    def write() -> None:
        for name, text in files.items():
            (repo / name).parent.mkdir(parents=True, exist_ok=True)
            (repo / name).write_text(text, encoding="utf-8")
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", "Plan")

    github = _github()
    context = PrContext(load_project(repo), github, APPROVERS, TRUSTED)
    claude = with_result(github, "plan", _claude(write))
    outcome = run_step("plan", 7, context, ClaudeRun(claude, repo=repo))
    return github, outcome.code


@pytest.mark.spec012_AC3
def test_a_plan_with_a_test_for_every_criterion_passes(git_repo: Path) -> None:
    github, code = _plan_run(git_repo, {PLAN: PLAN_TEXT})
    assert code == 0
    assert "outcome=ok" in _bodies(github)


@pytest.mark.spec012_AC3
def test_a_criterion_with_no_planned_test_is_named(git_repo: Path) -> None:
    github, code = _plan_run(git_repo, {PLAN: PLAN_TEXT.replace("- AC2", "- the rest")})
    assert code == 1
    assert "no planned test: AC2" in _bodies(github)
    assert "outcome=error" in _bodies(github)


@pytest.mark.spec012_AC3
def test_a_step_that_writes_no_plan_fails(git_repo: Path) -> None:
    github, code = _plan_run(git_repo, {"docs/plans/notes.md": "notes"})
    assert code == 1
    assert "no plan" in _bodies(github)


@pytest.mark.spec012_AC3
def test_only_the_test_list_counts(git_repo: Path) -> None:
    spec = "## Acceptance criteria\n\n- **AC1** A.\n"
    assert acs_without_test(spec, "AC1 is discussed.\n\n## Tests\n\n- none yet\n") == [1]
    assert acs_without_test(spec, "## Tests\n\n- AC1: a.\n") == []
    assert acs_without_test(spec, "## Tests\n\n- AC10: a.\n") == [1]


@pytest.mark.spec012_AC4
def test_a_plan_step_that_writes_a_test_fails(git_repo: Path) -> None:
    files = {PLAN: PLAN_TEXT, "backend/tests/test_greeting.py": "x = 1\n"}
    github, code = _plan_run(git_repo, files)
    assert code == 1
    assert "backend/tests/test_greeting.py" in _bodies(github)


# The pipeline on GitHub --------------------------------------------------------------------------


@pytest.mark.spec012_AC1
def test_the_pipeline_plans_before_the_tests() -> None:
    assert next_move(PrState(spec_approved=True, head="h")).step == "plan"


@pytest.mark.spec012_AC7
def test_the_pipeline_stops_for_the_plan_approval() -> None:
    move = next_move(PrState(spec_approved=True, head="h", plan_posted=True, plan_challenged=True))
    assert move.step is None
    assert APPROVE in move.message


@pytest.mark.spec012_AC11
@pytest.mark.parametrize("changes", [{"plan_approved": True}, {"plan_review": False}])
def test_the_pipeline_goes_on_to_tests(changes: dict[str, bool]) -> None:
    state = PrState(spec_approved=True, head="h", plan_posted=True)
    assert next_move(replace(state, **changes)).step == "tests"


@pytest.mark.spec012_AC7
def test_the_approval_restarts_the_pipeline() -> None:
    event = {
        "action": "created",
        "issue": {"number": 7, "pull_request": {}},
        "comment": {"id": 1, "body": APPROVE, "user": {"login": OWNER}},
    }
    assert read_trigger("issue_comment", event) is not None


# What the team is told ---------------------------------------------------------------------------


def _words(*parts: str) -> str:
    """A team file's text on one line, lower case."""
    return " ".join(ROOT.joinpath(*parts).read_text(encoding="utf-8").split()).lower()


@pytest.mark.spec012_AC2
@pytest.mark.parametrize(
    "part",
    ["## tests", "## changes", "## what could break it", "## approaches", "types, functions"],
)
def test_the_plan_template_covers_what_the_spec_leaves_open(part: str) -> None:
    assert part in _words("templates", "plan.md")


@pytest.mark.spec012_AC2
@pytest.mark.spec012_AC4
@pytest.mark.spec012_AC5
@pytest.mark.spec012_AC6
@pytest.mark.parametrize(
    "rule",
    ["do not restate the spec", "no tests and no code", "ai:needs-human", "what changed"],
)
def test_the_plan_skill_holds_its_rules(rule: str) -> None:
    assert rule in _words("skills", "plan", "SKILL.md")


@pytest.mark.spec012_AC4
def test_the_tests_step_no_longer_writes_the_plan() -> None:
    assert "approved plan" in _words("skills", "tests", "SKILL.md")


@pytest.mark.spec012_AC13
@pytest.mark.spec012_AC14
def test_the_review_compares_the_code_with_the_plan() -> None:
    text = _words("skills", "review", "SKILL.md")
    assert "approved plan" in text
    assert "plan changed during the build" in text


@pytest.mark.spec012_AC14
@pytest.mark.spec083_AC3
def test_the_build_never_changes_the_approved_plan() -> None:
    text = _words("skills", "implement", "SKILL.md")
    assert "never change the spec or the approved plan" in text
    assert "update the plan" not in text


@pytest.mark.spec012_AC15
def test_the_walkthrough_points_to_the_approved_plan() -> None:
    assert "plan approved" in _words("skills", "walkthrough", "SKILL.md")
