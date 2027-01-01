"""What harness-step does after a plan challenge: check that both questions are answered, and undo
the findings of a challenge that did not finish.
"""

from dataclasses import dataclass, field

from vidhi.core.context import PrContext
from vidhi.core.github import GitHub
from vidhi.core.ledger import Ledger, parse_ruling, save_ledger
from vidhi.core.outcome import Outcome
from vidhi.core.owner import is_approver_comment
from vidhi.core.part_findings import challenge_problems
from vidhi.core.replan import Redo
from vidhi.core.risks import mark_security
from vidhi.core.steps import PLAN_CHALLENGE
from vidhi.core.team_message import working
from vidhi.services.answer_check import CHALLENGE_QUESTIONS, check_answers
from vidhi.services.owner_commands import load_ledger
from vidhi.services.parts import ask_parts, reopen_questions, withdraw_closed
from vidhi.services.risks import post_risk_list
from vidhi.services.update_branch import Merge


@dataclass(frozen=True)
class Before:
    """What to compare with after a step: the commit, the findings, the latest
    comment and the branch."""

    commit: str = ""
    findings: Ledger = field(default_factory=Ledger)
    last_comment: int = 0
    branch: str = ""
    # The merge the update step started.
    merge: Merge | None = None
    # The redo of tests a revised plan started, when there is one.
    redo: Redo | None = None
    # Why the step cannot start after all.
    refusal: str = ""


def close_challenge(
    context: PrContext[GitHub], pr: int, *, before: Before, finished: bool
) -> Outcome | None:
    """Check a challenge and, when it is not complete, take back its findings and say so on the
    PR. None when Claude did not finish, so there was nothing to check."""
    checked = None
    if finished:
        questions = {**CHALLENGE_QUESTIONS, **_risk_questions(context, pr)}
        checked = check_answers(context, pr, questions, last_comment=before.last_comment)
    problems = _part_problems(context, pr, before) if checked else []
    if checked and not checked.code and not problems:
        withdraw_closed(context, pr, load_ledger(context.github, context.project, pr))
        ask_parts(context, pr)
        post_risk_list(context, pr, since=before.last_comment)
        return checked
    now = load_ledger(context.github, context.project, pr)
    restored = _with_rulings(context, pr, before, now)
    if now != restored:
        save_ledger(context.github, pr=pr, ledger=restored, project=context.project.id)
        reopen_questions(context, pr)
        withdraw_closed(context, pr, restored)
    note = "The plan challenge did not finish, so it recorded no findings."
    reasons = [line.text for line in checked.lines] if checked else []
    context.github.create_comment(pr, working(" ".join([note, *reasons, *problems])))
    if problems:
        return Outcome(code=1)
    return checked


def _part_problems(context: PrContext[GitHub], pr: int, before: Before) -> list[str]:
    """What the challenge did not say about the parts of the findings it added."""
    findings = load_ledger(context.github, context.project, pr).findings
    known = {f.id for f in before.findings.findings}
    new = [f.id for f in findings if f.step == PLAN_CHALLENGE and f.id not in known]
    return challenge_problems(findings, new)


def _risk_questions(context: PrContext[GitHub], pr: int) -> dict[str, str]:
    """A heading the challenge must answer for each proposed risk."""
    findings = load_ledger(context.github, context.project, pr).findings
    return {
        f"Risk {f.id}": (
            f"The plan challenge does not say whether it agrees with the harm line of {f.id}."
        )
        for f in findings
        if f.status == "proposed"
    }


def _with_rulings(context: PrContext[GitHub], pr: int, before: Before, now: Ledger) -> Ledger:
    """The findings as they were before the challenge, keeping what the owner ruled meanwhile."""
    ruled: set[str] = set()
    for comment in context.github.comments(pr):
        ruling = parse_ruling(comment.body)
        later = comment.id > before.last_comment
        if ruling and later and is_approver_comment(comment, context.approvers):
            ruled.update(ruling.ids)
    current = {finding.id: finding for finding in now.findings}
    kept = Ledger(
        tuple(current.get(f.id, f) if f.id in ruled else f for f in before.findings.findings)
    )
    # A security mark stays: without it the finding could be accepted as a risk.
    marked = {f.id for f in now.findings if f.security and f.step == PLAN_CHALLENGE}
    for finding in kept.findings:
        if finding.id in marked and not finding.security:
            kept = mark_security(kept, finding.id)
    return kept
