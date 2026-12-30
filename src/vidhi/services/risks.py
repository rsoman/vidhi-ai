"""Marks a finding as about security, checks the plan's list of risks, posts the risk list,
accepts the listed risks and answers approvals from people who may not give them.
"""

from dataclasses import replace
from pathlib import Path

from vidhi.core import risks
from vidhi.core.commands import APPROVE_PLAN, is_command
from vidhi.core.context import PrContext
from vidhi.core.github import Comment, GitHub
from vidhi.core.ledger import Finding, Ledger, LedgerError, save_ledger
from vidhi.core.outcome import Outcome
from vidhi.core.owner import is_approver_comment, not_approver_reason
from vidhi.core.plan_record import answered_comments
from vidhi.core.team_message import your_turn
from vidhi.core.written_answers import answer
from vidhi.services.owner_commands import (
    apply_owner_commands,
    load_ledger,
    refused,
    require_owner,
)
from vidhi.services.plan_refusal import plan_of
from vidhi.services.team_post import post_team


def mark_security(
    context: PrContext[GitHub], pr: int, finding_id: str, *, role: str | None
) -> Outcome:
    """Mark a plan finding as about security. Only the lead engineer or an approver may."""
    github, project = context.github, context.project
    try:
        if role is None:
            require_owner(github, "security", role=role, approvers=context.approvers)
        elif role != "lead-engineer":
            raise LedgerError(f"Only the lead engineer marks a security finding, not {role}")
        ledger = risks.mark_security(load_ledger(github, project, pr), finding_id)
    except LedgerError as error:
        return refused(f"Ledger unchanged: {error}")
    save_ledger(github, pr=pr, ledger=ledger, project=project.id)
    return Outcome()


def risk_problems(repo: Path, spec: str, findings: tuple[Finding, ...]) -> list[str]:
    """What is wrong with the list of risks in this spec's plan."""
    plan = plan_of(repo, spec)
    return risks.plan_risk_problems(plan.read_text(encoding="utf-8"), findings) if plan else []


def post_risk_list(context: PrContext[GitHub], pr: int, *, since: int) -> None:
    """List the proposed risks, each with what the lead engineer said about it after `since`."""
    github, project = context.github, context.project
    offered = [f for f in load_ledger(github, project, pr).findings if f.status == "proposed"]
    if not offered:
        return
    texts = [c.body for c in github.comments(pr) if c.id > since and c.author in context.trusted]
    views = {
        f.id: next(filter(None, (answer(text, f"Risk {f.id}") for text in texts)), "")
        for f in offered
    }
    post_team(github, pr, your_turn(risks.risk_list(project.id, offered, views)))


def accept_listed(
    context: PrContext[GitHub], pr: int, comments: list[Comment], *, approval: int
) -> list[str]:
    """Accept the risks that the list before this approval showed, and name those now accepted."""
    github, project = context.github, context.project
    shown = risks.listed_entries(
        comments, project=project.id, trusted=context.trusted, before=approval
    )
    ledger = load_ledger(github, project, pr)
    findings = tuple(
        replace(f, status="dismissed", history=(*f.history, f.status))
        if f.status == "proposed" and risks.list_entry(f) in shown
        else f
        for f in ledger.findings
    )
    if findings != ledger.findings:
        save_ledger(github, pr=pr, ledger=Ledger(findings), project=project.id)
    return [f.id for f in findings if f.is_accepted_risk and risks.list_entry(f) in shown]


def before_approval(context: PrContext[GitHub], *, pr: int) -> list[Comment]:
    """While a risk is proposed, apply the rulings that are waiting and answer anyone who may not
    approve, then give the comments as they are now."""
    if _has_proposed(context, pr):
        applied = apply_owner_commands(context, pr=pr, defer=False)
        # Accepting now could overtake a ruling the owner already gave.
        if applied.code:
            raise LedgerError("A ruling could not be applied, so the plan approval waits")
        reply_to_ignored_approvals(context, pr=pr, comments=context.github.comments(pr))
    return context.github.comments(pr)


def _has_proposed(context: PrContext[GitHub], pr: int) -> bool:
    """Whether a risk waits for the owner."""
    ledger = load_ledger(context.github, context.project, pr)
    return any(f.status == "proposed" for f in ledger.findings)


def reply_to_ignored_approvals(
    context: PrContext[GitHub], *, pr: int, comments: list[Comment]
) -> None:
    """While a risk is proposed, tell anyone else who approves the plan why it does not count."""
    project = context.project.id
    if not _has_proposed(context, pr):
        return
    answered = answered_comments(comments, project=project, trusted=context.trusted)
    for comment in comments:
        ignored = is_command(comment.body, APPROVE_PLAN.word) and not is_approver_comment(
            comment, context.approvers
        )
        if ignored and comment.id not in answered:
            reason = f"`{APPROVE_PLAN.word}` from {comment.author} was ignored: "
            marker = f"<!-- harness-command v1 project={project} comment={comment.id} -->"
            text = f"{reason}{not_approver_reason(comment)}.\n{marker}"
            post_team(context.github, pr, your_turn(text))
