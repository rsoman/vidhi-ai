"""Checks the engineer's self-check: after a build or a fix, where the findings it leaves out are
put back so the next run deals with them again, and after a change to a plan."""

from collections.abc import Sequence
from pathlib import Path

from vidhi.adapters.git import commit_id
from vidhi.core.context import PrContext
from vidhi.core.github import Comment, GitHub
from vidhi.core.ledger import Finding, Ledger, save_ledger
from vidhi.core.outcome import Outcome
from vidhi.core.plan_standing import PlanStanding
from vidhi.core.reviewed import work_began_at
from vidhi.core.run_record import read_run_records
from vidhi.core.self_check import self_check_gaps
from vidhi.core.team_message import working
from vidhi.services.owner_commands import load_ledger
from vidhi.services.plan_challenge import Before


def before_code(
    context: PrContext[GitHub], pr: int, *, step: str, comments: list[Comment]
) -> Before:
    """What to compare with after a build or a fix. When its last run did not finish, the work
    began where that run did."""
    records = read_run_records(comments, project=context.project.id, trusted=context.trusted)
    runs = [r for r in records if r.fields["step"] == step]
    unfinished = bool(runs) and runs[-1].fields["outcome"] != "ok"
    began = work_began_at(runs, step) if unfinished else None
    return Before(
        commit=began or context.github.pull_request(pr).head_sha,
        findings=load_ledger(context.github, context.project, pr),
        last_comment=max((c.id for c in context.github.comments(pr)), default=0),
    )


def check_self_check(
    context: PrContext[GitHub], pr: int, repo: Path, *, before: Before, finished: bool
) -> Outcome | None:
    """Check the self-check of a step that pushed code. None when there is nothing to report."""
    if commit_id(repo, "HEAD") == before.commit:
        return None
    ledger = load_ledger(context.github, context.project, pr)
    fixed = _fixed(before.findings, ledger)
    texts = _team_texts(context, pr, since=before.last_comment)
    gaps = self_check_gaps(texts, fixed)
    if gaps.uncovered:
        _put_back(context, pr, ledger, before.findings, gaps.uncovered)
    # A run that did not finish says so itself, so only findings put back need a word here.
    if not gaps.message or not (finished or gaps.uncovered):
        return None
    context.github.create_comment(pr, working(gaps.message))
    outcome = Outcome(code=1)
    outcome.warn(gaps.message)
    return outcome


def plan_check_gaps(
    context: PrContext[GitHub], pr: int, *, findings: Sequence[Finding], standing: PlanStanding
) -> str:
    """What the self-check of a changed plan leaves out, or "". It covers the findings the plan
    was changed for and is posted since the last finished plan run."""
    handled = [
        f.id for f in findings if f.id in standing.to_answer and f.status in ("accepted", "upheld")
    ]
    if not handled:
        return ""
    since = standing.version.id if standing.version else 0
    texts = _team_texts(context, pr, since=since)
    return self_check_gaps(texts, handled, work="changed the plan", what="the change").message


def _team_texts(context: PrContext[GitHub], pr: int, *, since: int) -> list[str]:
    """The comments the team posted after this one."""
    return [
        comment.body
        for comment in context.github.comments(pr)
        if comment.id > since and comment.author in context.trusted
    ]


def _fixed(before: Ledger, now: Ledger) -> list[str]:
    """The ids of the findings this run resolved."""
    open_before = {f.id for f in before.findings if f.status != "resolved"}
    return [f.id for f in now.findings if f.status == "resolved" and f.id in open_before]


def _put_back(
    context: PrContext[GitHub], pr: int, now: Ledger, before: Ledger, ids: tuple[str, ...]
) -> None:
    """Give these findings back what they were before the run, and leave every other one alone."""
    findings = tuple(before.get(f.id) if f.id in ids else f for f in now.findings)
    save_ledger(context.github, pr=pr, ledger=Ledger(findings), project=context.project.id)
