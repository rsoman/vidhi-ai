"""Where a plan stands: whether the lead engineer has read it, which of its findings are not closed,
and whether an approval counts.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field

from vidhi.core.github import Comment
from vidhi.core.ledger import CLOSED, Finding, parse_ruling
from vidhi.core.markers import read_markers
from vidhi.core.owner import is_approver_comment
from vidhi.core.plan_gate import PLAN_STEP, plan_state
from vidhi.core.run_record import read_run_records
from vidhi.core.step_approval import step_runs
from vidhi.core.steps import PLAN_CHALLENGE

NOT_READ = "This approval does not count: the lead engineer has not read this plan yet."
# The hidden line on the comment that says which parts a plan misses.
INCOMPLETE_KIND = "plan-incomplete"


@dataclass(frozen=True)
class PlanStanding:
    """What is known about the latest plan on a PR."""

    version: Comment | None = None
    # The latest approval written after the plan, its challenge and any ruling on its findings.
    approval: Comment | None = None
    ignored: tuple[str, ...] = ()
    challenged: bool = False
    # The plan findings that are not closed, and those of them the engineer has to answer now.
    unclosed: tuple[str, ...] = ()
    to_answer: tuple[str, ...] = ()
    # For each plan finding, the id of the latest comment in which the owner ruled on it.
    rulings: dict[str, int] = field(default_factory=dict[str, int])
    # What the latest plan misses, or "" when it is complete. Nothing is approved while it is set.
    incomplete: str = ""

    @property
    def approved(self) -> bool:
        """Whether the plan was challenged, has no open finding and was then approved."""
        return self.approval is not None and self.challenged and not self.unclosed


# Exempt from the argument limit: each is a separate fact about the PR or who counts on it.
def plan_standing(  # noqa: PLR0913
    comments: list[Comment],
    findings: Iterable[Finding],
    *,
    head: str,
    project: str,
    trusted: frozenset[str],
    approvers: frozenset[str],
) -> PlanStanding:
    """Work out where the plan stands from the PR's comments, oldest first, and its findings."""
    plans = step_runs(comments, step=PLAN_STEP, project=project, trusted=trusted)
    challenges = step_runs(comments, step=PLAN_CHALLENGE, project=project, trusted=trusted)
    challenge = next((comment for comment, end in reversed(challenges) if end == "ok"), None)
    last_challenge = challenge.id if challenge else 0
    ours = [f for f in findings if f.step == PLAN_CHALLENGE]
    ruled = {f.id for f in ours if {"upheld", "dismissed"} & {f.status, *f.history}}
    rulings = _rulings(comments, ruled, approvers)
    state = plan_state(
        comments,
        project=project,
        trusted=trusted,
        approvers=approvers,
        after=max(last_challenge, *rulings.values(), 0),
    )
    unclosed = [f for f in ours if f.status not in CLOSED]
    last_plan = state.version.id if state.version else 0
    incomplete = _missing_since(comments, last_plan, project=project, trusted=trusted)
    return PlanStanding(
        version=state.version,
        approval=None if incomplete else state.approval,
        incomplete=incomplete,
        ignored=state.ignored,
        # A plan run that failed may still have changed the plan, so every run counts here. A run
        # that left the commit the lead engineer read has changed nothing.
        challenged=challenge is not None
        and (
            last_challenge > max((comment.id for comment, _ in plans), default=0)
            or _read_commit(challenge, project, trusted) == head
        ),
        unclosed=tuple(f.id for f in unclosed),
        to_answer=tuple(
            f.id
            for f in unclosed
            if f.status != "disputed"
            and last_plan < max(last_challenge, rulings.get(f.id, 0) if f.status == "upheld" else 0)
        ),
        rulings=rulings,
    )


def _missing_since(
    comments: list[Comment], last_plan: int, *, project: str, trusted: frozenset[str]
) -> str:
    """What the harness found missing from a plan after the last complete one, or ""."""
    for comment in reversed(comments):
        if comment.id <= last_plan:
            break
        if comment.author in trusted and read_markers(
            comment.body, kind=INCOMPLETE_KIND, project=project
        ):
            return comment.body.split("\n", 1)[0]
    return ""


def _rulings(comments: list[Comment], ids: set[str], approvers: frozenset[str]) -> dict[str, int]:
    """For each of these findings, the latest comment in which an approver ruled on it."""
    latest: dict[str, int] = {}
    for comment in comments:
        ruling = parse_ruling(comment.body)
        if ruling is not None and is_approver_comment(comment, approvers):
            latest.update({i: comment.id for i in ruling.ids if i in ids})
    return latest


def _read_commit(challenge: Comment, project: str, trusted: frozenset[str]) -> object:
    """The commit the lead engineer read in this challenge."""
    records = read_run_records([challenge], project=project, trusted=trusted)
    return records[-1].fields.get("head")


def early_approval(comment: Comment, at_the_time: PlanStanding, now: PlanStanding) -> str | None:
    """Why this approval did not count when it was written, or None. at_the_time is the standing
    from the comments up to this one."""
    if at_the_time.incomplete:
        return at_the_time.incomplete
    if at_the_time.version is None:
        return None
    if not at_the_time.challenged:
        return NOT_READ
    if now.version != at_the_time.version:
        # The plan was revised since, so the findings of today say nothing about this approval.
        return None
    ruled_later = {i for i, ruling in now.rulings.items() if ruling > comment.id}
    ids = sorted(ruled_later | set(now.unclosed))
    if not ids:
        return None
    return f"This approval does not count while plan findings are open ({', '.join(ids)})."
