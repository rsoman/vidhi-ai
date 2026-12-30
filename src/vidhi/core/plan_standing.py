"""Where a plan stands: whether the lead engineer has read it, which of its findings are not closed,
and whether an approval counts.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from vidhi.core.choices import choice_pending, lapsed_to
from vidhi.core.commands import APPROVE_PLAN, REVISE_PLAN, is_command
from vidhi.core.github import Comment
from vidhi.core.ledger import CLOSED, Finding, parse_ruling
from vidhi.core.markers import read_markers
from vidhi.core.next_step import dismiss
from vidhi.core.owner import is_approver_comment
from vidhi.core.part_findings import held as held_findings
from vidhi.core.part_findings import holders
from vidhi.core.parts import choices
from vidhi.core.plan_gate import INCOMPLETE_KIND, PLAN_STEP, plan_state, revision_requests
from vidhi.core.plan_record import PlanRecord, answered_comments, plan_records
from vidhi.core.risks import (
    list_entry,
    listed_entries,
    mixed_approval,
    not_shown,
    upholds_too,
)
from vidhi.core.run_record import read_run_records
from vidhi.core.step_approval import step_runs
from vidhi.core.steps import PLAN_CHALLENGE
from vidhi.core.team_message import without_state

NOT_READ = "This approval does not count: the lead engineer has not read this plan yet."
PLAN_CHANGED = (
    "The plan changed since you approved it. The lead engineer reads it again, then comment "
    f"`{APPROVE_PLAN.word}`."
)
# Whether the plan files at a commit, those named included, read the same as they do now.
Same = Callable[[str, tuple[str, ...]], bool]


@dataclass(frozen=True)
class PlanStanding:
    """What is known about the latest plan on a PR."""

    version: Comment | None = None
    # The approval that counts for the plan as it reads now, before any open finding.
    approval: Comment | None = None
    ignored: tuple[str, ...] = ()
    challenged: bool = False
    # The plan findings offered to the owner as risks.
    risks: tuple[str, ...] = ()
    # Those of them that were in no risk list when the approval was given, or are in none now.
    unshown: tuple[str, ...] = ()
    # The plan findings that are not closed, and those of them the engineer has to answer now.
    unclosed: tuple[str, ...] = ()
    to_answer: tuple[str, ...] = ()
    # For each plan finding, the id of the latest comment in which the owner ruled on it.
    rulings: dict[str, int] = field(default_factory=dict[str, int])
    # The second problems the owner has a question on.
    asking: tuple[str, ...] = ()
    # What the latest plan misses, or "" when it is complete. Nothing is approved while it is set.
    incomplete: str = ""
    # The saved approval whose plan reads the same as now.
    record: PlanRecord | None = None
    # Whether the plan reads differently from the one that was approved or read.
    changed: bool = False
    # The ids of every approval the harness has ever accepted.
    accepted: frozenset[int] = frozenset()
    # Whether a request to revise the plan is waiting for its answer.
    revising: bool = False

    @property
    def lapsed(self) -> bool:
        """Whether a plan was approved and the plan reads differently from every approved one."""
        return bool(self.accepted) and self.record is None

    @property
    def approved(self) -> bool:
        """Whether the plan was challenged, has no open finding and was then approved."""
        read = self.challenged and not self.unclosed and not self.unshown
        return self.approval is not None and read


# Exempt from the argument limit: each is a separate fact about the PR or who counts on it.
def plan_standing(  # noqa: PLR0913
    comments: list[Comment],
    findings: Iterable[Finding],
    *,
    head: str,
    project: str,
    trusted: frozenset[str],
    approvers: frozenset[str],
    same: Same | None = None,
) -> PlanStanding:
    """Work out where the plan stands from the PR's comments, oldest first, and its findings."""
    findings = tuple(findings)
    same = same or (lambda commit, _: commit == head)
    plans = step_runs(comments, step=PLAN_STEP, project=project, trusted=trusted)
    challenges = step_runs(comments, step=PLAN_CHALLENGE, project=project, trusted=trusted)
    finished = [comment for comment, end in challenges if end == "ok"]
    reads = _Reads(plans, finished, project, trusted, same)
    last_challenge = finished[-1].id if finished else 0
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
    # A proposed risk is not open: the owner decides it with the approval, once it is listed.
    risks = [f.id for f in ours if f.status == "proposed"]
    shown = listed_entries(comments, project=project, trusted=trusted)
    listed = {f.id for f in ours if f.status == "proposed" and list_entry(f) in shown}
    unclosed = [f for f in ours if f.status not in (*CLOSED, "proposed")]
    waiting = [f for f in ours if f.status not in CLOSED]
    last_plan = state.version.id if state.version else 0
    part = choices(comments, project=project, trusted=trusted)
    aside = held_findings(findings)
    pending = choice_pending(comments, project=project, trusted=trusted, approvers=approvers)
    records = plan_records(comments, project=project, trusted=trusted)
    lapse = lapsed_to(comments, project=project, trusted=trusted, approvers=approvers)
    held = next(
        (r for r in reversed(records) if r.approval > lapse and same(r.head, r.files)), None
    )
    read = held is not None or reads.read(finished[-1] if finished else None)
    edited = bool(records) or (bool(finished) and reads.untouched(finished[-1]))
    incomplete = (
        "" if held else _missing_since(comments, last_plan, project=project, trusted=trusted)
    )
    if held:
        approval = next((c for c in comments if c.id == held.approval), held.comment)
    else:
        after = max(part.plan_lapse, lapse, *rulings.values(), 0)
        approval = _new_approval(comments, reads, after=after, approvers=approvers)
    return PlanStanding(
        version=state.version,
        approval=None if incomplete or pending else approval,
        incomplete=incomplete,
        ignored=state.ignored,
        challenged=read and not set(risks) - listed,
        risks=tuple(risks),
        unshown=_unshown(comments, ours, approval, project=project, trusted=trusted),
        unclosed=tuple(f.id for f in unclosed),
        to_answer=tuple(
            f.id
            for f in waiting
            if f.status != "disputed"
            and f.id not in aside
            and not (f.status == "proposed" and f.id in listed)
            and last_plan < max(last_challenge, rulings.get(f.id, 0) if f.status == "upheld" else 0)
        ),
        asking=tuple(f.id for f in holders(findings)),
        rulings=rulings,
        record=held,
        changed=not read and edited,
        accepted=frozenset(r.approval for r in records),
        revising=bool(_waiting(comments, project, trusted, approvers)),
    )


def _unshown(
    comments: list[Comment],
    findings: list[Finding],
    approval: Comment | None,
    *,
    project: str,
    trusted: frozenset[str],
) -> tuple[str, ...]:
    """The proposed risks that were in no list before the approval, or are in none yet."""
    before = approval.id if approval else None
    shown = listed_entries(comments, project=project, trusted=trusted, before=before)
    offered = [f for f in findings if f.status == "proposed"]
    return tuple(f.id for f in offered if list_entry(f) not in shown)


def _waiting(
    comments: list[Comment], project: str, trusted: frozenset[str], approvers: frozenset[str]
) -> tuple[Comment, ...]:
    """The requests to revise the plan that these comments leave unanswered."""
    return revision_requests(
        comments, project=project, trusted=trusted, approvers=approvers
    ).waiting


@dataclass(frozen=True)
class _Reads:
    """The plan runs and finished challenges, to tell which text the lead engineer read."""

    plans: list[tuple[Comment, object]]
    challenges: list[Comment]
    project: str
    trusted: frozenset[str]
    same: Same

    def untouched(self, challenge: Comment) -> bool:
        """Whether no plan run came after this challenge."""
        return challenge.id > max((comment.id for comment, _ in self.plans), default=0)

    def read(self, challenge: Comment | None) -> bool:
        """Whether the plan reads now as it did in this challenge."""
        if challenge is None:
            return False
        records = read_run_records([challenge], project=self.project, trusted=self.trusted)
        commit = records[-1].fields.get("head")
        # A record without its commit can only be trusted while no plan run came after it.
        return self.same(str(commit), ()) if commit else self.untouched(challenge)


def _new_approval(
    comments: list[Comment], reads: _Reads, *, after: int, approvers: frozenset[str]
) -> Comment | None:
    """The latest approval not yet saved that was given for the plan as it reads now."""
    answered = answered_comments(comments, project=reads.project, trusted=reads.trusted)
    first_plan = next((c.id for c, end in reads.plans if end == "ok"), None)
    for comment in reversed(comments):
        if comment.id <= after or comment.id in answered:
            continue
        if not is_command(comment.body, APPROVE_PLAN.word):
            continue
        if not is_approver_comment(comment, approvers) or upholds_too(comment.body):
            continue
        if first_plan is None or comment.id < first_plan:
            continue
        # An approval posted while a request to revise was waiting does not count, then or later.
        up_to_it = [c for c in comments if c.id <= comment.id]
        if _waiting(up_to_it, reads.project, reads.trusted, approvers):
            continue
        before = [c for c in reads.challenges if c.id < comment.id]
        if reads.read(before[-1] if before else None):
            return comment
    return None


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
            return without_state(comment.body).split("\n", 1)[0]
    return ""


def _rulings(comments: list[Comment], ids: set[str], approvers: frozenset[str]) -> dict[str, int]:
    """For each of these findings, the latest comment in which an approver ruled on it."""
    latest: dict[str, int] = {}
    for comment in comments:
        ruling = parse_ruling(comment.body)
        if ruling is not None and is_approver_comment(comment, approvers):
            latest.update({i: comment.id for i in ruling.ids if i in ids})
    return latest


def _question_open(ids: tuple[str, ...]) -> str | None:
    """Why no approval counts while the owner has a question on a part, or None with no question."""
    if not ids:
        return None
    return f"This approval does not count while the question on {', '.join(ids)} is open."


def early_approval(comment: Comment, at_the_time: PlanStanding, now: PlanStanding) -> str | None:
    """Why this approval did not count when it was written, or None. at_the_time is the standing
    from the comments up to this one."""
    if upholds_too(comment.body):
        return mixed_approval()
    # A risk that was never shown is the reason given before any other.
    if at_the_time.unshown:
        return not_shown(at_the_time.unshown)
    if at_the_time.incomplete:
        return at_the_time.incomplete
    if at_the_time.asking or at_the_time.version is None:
        return _question_open(at_the_time.asking)
    if not at_the_time.challenged:
        if not at_the_time.changed:
            return NOT_READ
        # An approval of a plan that was revised since needs no answer.
        return PLAN_CHANGED if now.version == at_the_time.version else None
    if at_the_time.revising:
        return (
            f"This approval does not count: a `{REVISE_PLAN.word}` request was waiting. Comment "
            f"`{APPROVE_PLAN.word}` once it is answered."
        )
    if now.version != at_the_time.version:
        # The plan was revised since, so the findings of today say nothing about this approval.
        return None
    ruled_later = {i for i, ruling in now.rulings.items() if ruling > comment.id}
    ids = sorted(ruled_later | set(now.unclosed))
    if not ids:
        return None
    named = ", ".join(ids)
    ways = "".join(f"\n{dismiss(i)}" for i in now.unclosed)
    return f"This approval does not count while plan findings are open ({named}).{ways}"
