"""Where a plan stands, for every order of plan, challenge, ruling and approval (spec 046)."""

import pytest

from tests.fakes import BOT
from vidhi.core.github import Comment
from vidhi.core.ledger import Finding
from vidhi.core.plan_standing import PlanStanding, plan_standing

OWNER = "the-owner"
HEAD = "h2"
APPROVE = "/approve-plan"


def _run(step: str, head: str = "h1", outcome: str = "ok") -> str:
    """A run record, cut down to the fields that are read."""
    return (
        f"<!-- harness-run v1 project=example role=engineer step={step} round=1 "
        f"outcome={outcome} head={head} -->"
    )


PLAN = _run("plan", "h0")
# The plan reads now as it did when this challenge read it, or has changed since.
CHALLENGE = _run("plan-challenge", HEAD)
EARLIER_TEXT = _run("plan-challenge")


# How a finding got to a status, as the findings record keeps it.
EARLIER = {
    "open": [],
    "accepted": ["open"],
    "disputed": ["open"],
    "upheld": ["open", "disputed"],
    "dismissed": ["open", "disputed"],
    "resolved": ["open", "accepted"],
}


def plan_finding(finding_id: str = "P1", status: str = "open", rule: str = "promise 3") -> Finding:
    """A finding of the plan challenge with this status."""
    return Finding.from_dict(
        {
            "id": finding_id,
            "step": "plan-challenge",
            "round": 1,
            "blocking": False,
            "confidence": "high",
            "rule": rule,
            "file": "docs/plans/001-greeting.md",
            "line_start": None,
            "line_end": None,
            "evidence": "Commands are parsed by text.",
            "status": status,
            "history": EARLIER[status],
        }
    )


def _standing(bodies: list[str], *findings: Finding) -> PlanStanding:
    """The standing after these comments. Run records are the harness's, the rest the owner's."""
    comments = [
        Comment(number, body, BOT if "harness-run" in body else OWNER)
        for number, body in enumerate(bodies, start=1)
    ]
    return plan_standing(
        comments,
        findings,
        head=HEAD,
        project="example",
        trusted=frozenset({BOT, OWNER}),
        approvers=frozenset({OWNER}),
    )


@pytest.mark.spec046_AC1
@pytest.mark.parametrize(
    ("bodies", "challenged"),
    [
        ([PLAN], False),
        ([PLAN, CHALLENGE], True),
        ([PLAN, _run("plan-challenge", outcome="stuck")], False),
        ([PLAN, EARLIER_TEXT, PLAN], False),
        ([PLAN, CHALLENGE, PLAN, CHALLENGE], True),
        # The engineer only rejected findings, so the plan is still the one that was read.
        ([PLAN, _run("plan-challenge", HEAD), _run("plan", HEAD)], True),
        # A plan run that failed may still have changed the plan.
        ([PLAN, EARLIER_TEXT, _run("plan", outcome="error")], False),
    ],
)
def test_a_plan_is_challenged_when_the_lead_engineer_read_it(
    bodies: list[str], challenged: bool
) -> None:
    assert _standing(bodies).challenged is challenged


@pytest.mark.spec046_AC7
@pytest.mark.parametrize(
    ("bodies", "status", "approved"),
    [
        ([PLAN, CHALLENGE, APPROVE], None, True),
        ([PLAN, APPROVE], None, False),
        ([PLAN, APPROVE, CHALLENGE], None, False),
        ([PLAN, CHALLENGE, APPROVE], "open", False),
        ([PLAN, CHALLENGE, APPROVE], "accepted", False),
        ([PLAN, CHALLENGE, APPROVE], "disputed", False),
        ([PLAN, CHALLENGE, APPROVE], "resolved", True),
        ([PLAN, CHALLENGE, APPROVE, "/dismiss P1"], "dismissed", False),
        ([PLAN, CHALLENGE, "/dismiss P1", APPROVE], "dismissed", True),
        # A ruling that changed nothing takes nothing back.
        ([PLAN, CHALLENGE, APPROVE, "/dismiss P1"], "resolved", True),
        ([PLAN, EARLIER_TEXT, APPROVE, PLAN], None, False),
        ([PLAN, EARLIER_TEXT, APPROVE, PLAN, CHALLENGE], None, False),
    ],
)
def test_an_approval_counts_only_when_it_comes_last(
    bodies: list[str], status: str | None, approved: bool
) -> None:
    findings = [plan_finding(status=status)] if status else []
    assert _standing(bodies, *findings).approved is approved


@pytest.mark.spec046_AC4
@pytest.mark.parametrize(
    ("bodies", "status", "to_answer"),
    [
        ([PLAN, CHALLENGE], "open", ("P1",)),
        ([PLAN, CHALLENGE, PLAN], "accepted", ()),
        # The next challenge found the revision did not solve it.
        ([PLAN, CHALLENGE, PLAN, CHALLENGE], "accepted", ("P1",)),
        ([PLAN, CHALLENGE, PLAN], "disputed", ()),
        ([PLAN, CHALLENGE, PLAN, "/uphold P1"], "upheld", ("P1",)),
        ([PLAN, CHALLENGE, PLAN, "/uphold P1", PLAN], "upheld", ()),
        ([PLAN, CHALLENGE, PLAN, "/uphold P2"], "accepted", ()),
        ([PLAN, CHALLENGE], "resolved", ()),
    ],
)
def test_the_engineer_answers_what_is_new_or_not_solved(
    bodies: list[str], status: str, to_answer: tuple[str, ...]
) -> None:
    assert _standing(bodies, plan_finding(status=status)).to_answer == to_answer


@pytest.mark.spec046_AC3
def test_only_plan_findings_hold_the_plan() -> None:
    code = Finding.from_dict(
        {
            "id": "R1",
            "step": "review",
            "round": 1,
            "blocking": True,
            "confidence": "high",
            "rule": "AC1",
            "file": None,
            "line_start": None,
            "line_end": None,
            "evidence": "x",
        }
    )
    assert _standing([PLAN, CHALLENGE, APPROVE], code).approved
