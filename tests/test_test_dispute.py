"""The engineer hands a test dispute to the harness, and the owner allows it by one comment."""

from collections.abc import Mapping
from pathlib import Path

import pytest

from tests.fakes import BOT, FakeGitHub
from tests.test_pipeline import Hub
from vidhi.core.context import PrContext
from vidhi.core.pipeline_trigger import read_trigger
from vidhi.core.project import Project, load_project
from vidhi.core.test_dispute import Standing, dispute_standing
from vidhi.services.gates import GateInput, gate_refusal
from vidhi.services.pipeline_plan import plan_feature
from vidhi.services.test_dispute import raise_dispute

OWNER = "the-owner"
APPROVERS = frozenset({OWNER})
TRUSTED = frozenset({BOT, OWNER})
ONE = '{"test": "test_adds", "file": "backend/tests/test_sum.py", "change": "Expect 3, not 4."}'
TWO = '{"test": "test_takes", "file": "backend/tests/test_less.py", "change": "Expect\\n1."}'
ALLOW = "/allow-test-change"


@pytest.fixture
def project(git_repo: Path) -> Project:
    """The example project."""
    return load_project(git_repo)


def _feature(*done: str) -> Hub:
    """A feature of the pipeline whose tests are frozen and whose steps ran up to here."""
    hub = Hub()
    hub.add_issue(1, "ai:pipeline")
    hub.add_pr(2, 1)
    hub.create_comment(2, "/approve-spec", OWNER)
    _records(hub, "plan", "tests", "review-tests", *done)
    return hub


def _records(hub: Hub, *steps: str) -> None:
    """Post finished run records on the current commit."""
    for step in steps:
        freeze = " freeze=h1" if step == "review-tests" else ""
        fields = f"project=example role=x step={step} round=1 outcome=ok head=h1{freeze}"
        hub.create_comment(2, f"<!-- harness-run v1 {fields} -->")


def _context(project: Project, hub: Hub) -> PrContext[Hub]:
    """The project on this GitHub."""
    return PrContext(project, hub, APPROVERS, TRUSTED)


def _dispute(project: Project, hub: Hub, *tests: str) -> None:
    """Raise a dispute about these tests, as the engineer does."""
    assert raise_dispute(_context(project, hub), 2, f"[{', '.join(tests)}]").code == 0


def _standing(hub: Hub) -> Standing:
    """Where the disputes on the PR stand."""
    return dispute_standing(hub.comments(2), project="example", trusted=TRUSTED, by=APPROVERS)


def _next(project: Project, hub: Hub, *, fresh: bool = False) -> tuple[str | None, str]:
    """The next step and what the owner is told."""
    move = plan_feature(_context(project, hub), hub.issue(1), fresh=fresh).move
    return move.step, move.message


@pytest.mark.spec056_AC8
def test_a_dispute_is_posted_once_with_each_test_its_file_and_the_change(
    project: Project,
) -> None:
    hub = _feature()
    _dispute(project, hub, ONE, TWO)
    said = hub.comments(2)[-1].body
    for part in (
        "test_adds",
        "backend/tests/test_sum.py",
        "Expect 3, not 4.",
        "test_takes",
        "Expect 1.",
    ):
        assert part in said


@pytest.mark.spec056_AC8
@pytest.mark.parametrize(
    "text",
    [
        "[]",
        "not json",
        '[{"test": "t", "file": "backend/tests/test_sum.py", "change": " "}]',
        '[{"test": "t", "file": "src/sum.py", "change": "x"}]',
        '[{"file": "backend/tests/test_sum.py", "change": "x"}]',
    ],
)
def test_a_dispute_with_no_change_or_no_test_is_refused(project: Project, text: str) -> None:
    hub = _feature()
    before = len(hub.comments(2))
    assert raise_dispute(_context(project, hub), 2, text).code == 1
    assert len(hub.comments(2)) == before


@pytest.mark.spec056_AC8
def test_a_waiting_dispute_stops_with_the_tests_and_the_two_comments(project: Project) -> None:
    hub = _feature()
    _dispute(project, hub, ONE, TWO)
    _records(hub, "implement")
    step, message = _next(project, hub)
    assert step is None
    assert (
        "Comment `/allow-test-change` to let the team change "
        "test_adds in backend/tests/test_sum.py: Expect 3, not 4.; "
        "test_takes in backend/tests/test_less.py: Expect 1." in message
    )
    assert "/run-next" in message


@pytest.mark.spec056_AC8
def test_run_next_sends_the_engineer_again_and_closes_the_dispute(project: Project) -> None:
    hub = _feature()
    _dispute(project, hub, ONE)
    _records(hub, "implement")
    hub.create_comment(2, "/run-next try a helper instead", OWNER)
    assert _next(project, hub, fresh=True)[0] == "implement"
    _records(hub, "implement", "review")
    assert "/allow-test-change" not in _next(project, hub)[1]


@pytest.mark.spec056_AC8
def test_another_comment_that_carries_on_does_not_skip_the_dispute(project: Project) -> None:
    hub = _feature()
    _dispute(project, hub, ONE)
    _records(hub, "implement")
    assert _next(project, hub, fresh=True)[0] is None


@pytest.mark.spec056_AC10
def test_a_dispute_that_was_turned_down_is_never_allowed_later(project: Project) -> None:
    hub = _feature()
    _dispute(project, hub, ONE)
    hub.create_comment(2, "/run-next", OWNER)
    _dispute(project, hub, TWO)
    hub.create_comment(2, ALLOW, OWNER)
    assert _standing(hub).excused == {"backend/tests/test_less.py"}


@pytest.mark.spec056_AC10
def test_the_stop_names_every_dispute_that_the_comment_would_allow(project: Project) -> None:
    hub = _feature()
    _dispute(project, hub, ONE)
    _dispute(project, hub, TWO)
    _records(hub, "implement")
    message = _next(project, hub)[1]
    assert "test_adds in backend/tests/test_sum.py" in message
    assert "test_takes in backend/tests/test_less.py" in message


@pytest.mark.spec056_AC9
@pytest.mark.parametrize("raised_by", ["implement", "fix"])
def test_the_allow_comment_runs_the_step_again_without_run_next(
    project: Project, raised_by: str
) -> None:
    hub = _feature(*(["implement"] if raised_by == "fix" else []))
    _dispute(project, hub, ONE)
    _records(hub, raised_by)
    hub.create_comment(2, ALLOW, OWNER)
    assert _next(project, hub)[0] == raised_by
    _records(hub, raised_by)
    assert _next(project, hub)[0] != raised_by


@pytest.mark.spec056_AC9
def test_the_allow_comment_is_one_the_pipeline_starts_on() -> None:
    event: Mapping[str, object] = {
        "action": "created",
        "issue": {"number": 2, "pull_request": {}},
        "comment": {"id": 5, "body": ALLOW, "user": {"login": OWNER}},
    }
    trigger = read_trigger("issue_comment", event)
    assert trigger is not None
    assert trigger.kind == "gate"


@pytest.mark.spec056_AC9
def test_the_fix_round_that_the_dispute_used_is_given_back(project: Project) -> None:
    hub = _feature("implement", "fix")
    _dispute(project, hub, ONE)
    _records(hub, "fix")
    gate = GateInput("fix", _context(project, hub), 2, hub.comments(2), 3)
    assert gate_refusal(gate) is not None
    hub.create_comment(2, ALLOW, OWNER)
    gate = GateInput("fix", _context(project, hub), 2, hub.comments(2), 3)
    assert gate_refusal(gate) is None
    assert _next(project, hub)[0] == "fix"


@pytest.mark.spec056_AC10
def test_the_permission_covers_the_named_files(project: Project) -> None:
    hub = _feature()
    standing = dispute_standing(hub.comments(2), project="example", trusted=TRUSTED, by=APPROVERS)
    assert standing.excused == frozenset()
    _dispute(project, hub, ONE)
    hub.create_comment(2, ALLOW, OWNER)
    _dispute(project, hub, TWO)
    hub.create_comment(2, ALLOW, OWNER)
    standing = dispute_standing(hub.comments(2), project="example", trusted=TRUSTED, by=APPROVERS)
    assert standing.excused == {"backend/tests/test_sum.py", "backend/tests/test_less.py"}
    assert not standing.all_allowed


@pytest.mark.spec056_AC10
def test_a_comment_with_no_dispute_before_it_covers_every_frozen_test(project: Project) -> None:
    hub = _feature()
    hub.create_comment(2, ALLOW, OWNER)
    _dispute(project, hub, ONE)
    standing = dispute_standing(hub.comments(2), project="example", trusted=TRUSTED, by=APPROVERS)
    assert standing.all_allowed


@pytest.mark.spec056_AC10
def test_a_dispute_written_by_someone_else_is_ignored() -> None:
    github = FakeGitHub()
    github.post_as("mallory", "<!-- harness-test-dispute v1 project=example data=%5B%5D -->")
    standing = dispute_standing(
        github.comments(5), project="example", trusted=TRUSTED, by=APPROVERS
    )
    assert standing.waiting == ()


@pytest.mark.spec056_AC10
def test_allow_all_opens_every_frozen_test_after_a_dispute(project: Project) -> None:
    hub = _feature()
    _dispute(project, hub, ONE)
    hub.create_comment(2, ALLOW, OWNER)
    assert not _standing(hub).all_allowed
    hub.create_comment(2, f"{ALLOW} all", OWNER)
    assert _standing(hub).all_allowed


@pytest.mark.spec056_AC10
def test_allow_all_from_someone_else_opens_nothing(project: Project) -> None:
    hub = _feature()
    _dispute(project, hub, ONE)
    hub.create_comment(2, f"{ALLOW} all", "mallory")
    assert not _standing(hub).all_allowed
