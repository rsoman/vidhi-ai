"""When a design counts as approved: an approver's /approve-design after the latest design.

A design version is the run record harness-step posts after a design run. These tests build the
PR's comments by hand, in order, and ask what state the design gate is in.
"""

import pytest

from vidhi.core.design_gate import design_state
from vidhi.core.github import Comment

BOT = "acme-team[bot]"
APPROVERS = frozenset({"the-owner"})
TRUSTED = frozenset({BOT, "the-owner"})
APPROVE = "/approve-design"


def _record(step: str = "design", outcome: str = "ok", project: str = "example") -> str:
    """A run record as harness-step posts it, cut down to the fields the gate reads."""
    return (
        f"<!-- harness-run v1 project={project} role=designer step={step} round=1 "
        f"outcome={outcome} -->"
    )


def _state(*comments: tuple[str, str]):
    """The design state of a PR holding these (author, body) comments, oldest first."""
    posted = [Comment(i, body, author) for i, (author, body) in enumerate(comments, start=1)]
    return design_state(posted, project="example", trusted=TRUSTED, approvers=APPROVERS)


@pytest.mark.spec009_AC8
def test_an_approval_after_the_design_approves_it() -> None:
    state = _state((BOT, _record()), ("the-owner", APPROVE))
    assert state.version is not None and state.version.id == 1
    assert state.approval is not None and state.approval.id == 2


@pytest.mark.spec009_AC8
def test_a_design_with_no_approval_is_not_approved() -> None:
    state = _state((BOT, _record()))
    assert state.version is not None
    assert state.approval is None


@pytest.mark.spec009_AC8
def test_the_approval_must_be_the_whole_first_line() -> None:
    state = _state((BOT, _record()), ("the-owner", f"I will {APPROVE} tomorrow"))
    assert state.approval is None


@pytest.mark.spec009_AC9
@pytest.mark.parametrize(
    ("author", "body", "reason"),
    [
        ("someone-else", APPROVE, "not an approver"),
        (BOT, APPROVE, "not an approver"),
        ("the-owner", f"{APPROVE}\n\nGenerated with [Claude Code](x)", "posted by Claude"),
    ],
)
def test_an_approval_that_does_not_count_is_named_with_the_reason(
    author: str, body: str, reason: str
) -> None:
    state = _state((BOT, _record()), (author, body))
    assert state.approval is None
    assert state.ignored == (f"ignored {APPROVE} from {author}: {reason}",)


@pytest.mark.spec009_AC10
def test_a_revised_design_needs_a_new_approval() -> None:
    state = _state((BOT, _record()), ("the-owner", APPROVE), (BOT, _record()))
    assert state.version is not None and state.version.id == 3
    assert state.approval is None


@pytest.mark.spec009_AC10
def test_a_new_approval_approves_the_revised_design() -> None:
    state = _state(
        (BOT, _record()), ("the-owner", APPROVE), (BOT, _record()), ("the-owner", APPROVE)
    )
    assert state.approval is not None and state.approval.id == 4


@pytest.mark.spec009_AC10
def test_a_failed_design_run_after_an_approval_closes_the_gate_again() -> None:
    """A run that stopped part way may still have changed the screens."""
    state = _state((BOT, _record()), ("the-owner", APPROVE), (BOT, _record(outcome="stuck")))
    assert state.version is not None and state.version.id == 1
    assert state.approval is None


@pytest.mark.spec009_AC11
def test_with_no_design_an_approval_counts_for_nothing() -> None:
    state = _state(("the-owner", APPROVE))
    assert state.version is None
    assert state.approval is None


@pytest.mark.spec009_AC11
def test_a_design_run_that_failed_is_not_a_design() -> None:
    state = _state((BOT, _record(outcome="error")), ("the-owner", APPROVE))
    assert state.version is None
    assert state.approval is None


@pytest.mark.spec009_AC11
@pytest.mark.parametrize(
    ("author", "body"),
    [
        ("mallory", _record()),
        (BOT, f"Quoted by an agent:\n{_record()}\nend"),
        (BOT, _record(step="tests")),
        (BOT, _record(project="other")),
    ],
)
def test_only_a_real_design_run_record_of_this_project_is_a_design(author: str, body: str) -> None:
    assert _state((author, body)).version is None
