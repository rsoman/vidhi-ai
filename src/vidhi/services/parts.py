"""Asks the owner what to do about a part of a plan, and acts on the answer."""

import re
from dataclasses import dataclass, field, replace

from vidhi.core.constants import NEEDS_HUMAN_LABEL
from vidhi.core.context import PrContext
from vidhi.core.github import Comment, GitHub
from vidhi.core.ledger import CLOSED, Finding, Ledger, LedgerError, save_ledger
from vidhi.core.markers import read_markers
from vidhi.core.outcome import Outcome
from vidhi.core.owner import is_approver_comment, not_approver_reason
from vidhi.core.part_findings import holders, root
from vidhi.core.parts import (
    ANSWER_KIND,
    HOLD_KIND,
    OTHERS,
    Asked,
    Choices,
    PartCall,
    answer_marker,
    answers_in,
    asked_questions,
    choices,
    line,
    question_text,
)
from vidhi.core.questions import comment as question_comment
from vidhi.core.questions import next_number, open_questions, strike_out
from vidhi.core.risks import propose
from vidhi.core.team_message import working, your_turn
from vidhi.services.ledger_load import load_ledger
from vidhi.services.team_post import post_team

# Where a drop may change files besides the plan.
DROP_FOLDERS = ("specs/", "docs/product/")


@dataclass
class Answered:
    """What the owner's answers change: the findings, the replies and the questions to touch."""

    ledger: Ledger
    replies: list[str] = field(default_factory=list[str])
    close: list[int] = field(default_factory=list[int])
    again: list[tuple[int, str]] = field(default_factory=list[tuple[int, str]])


def ask_parts(context: PrContext[GitHub], pr: int) -> None:
    """Ask one question for each part that has a second problem and no question yet."""
    findings = load_ledger(context.github, context.project, pr).findings
    comments = context.github.comments(pr)
    asked = asked_questions(comments, project=context.project.id, trusted=context.trusted)
    number = next_number(c.body for c in comments if c.author in context.trusted)
    done: set[str] = set()
    for finding in holders(findings):
        part = root(findings, finding)
        if part in done:
            continue
        done.add(part)
        if finding.id not in asked:
            context.github.add_labels(pr, [NEEDS_HUMAN_LABEL])
            post_team(context.github, pr, your_turn(_body(context, number, finding, findings)))
            number += 1


def apply_answers(context: PrContext[GitHub], pr: int, ledger: Ledger) -> Answered:
    """Read the answers to the open part questions that were not read yet. The newest counts."""
    project = context.project.id
    comments = context.github.comments(pr)
    result = Answered(ledger)
    read = {
        (int(m.fields["comment"]), int(m.fields["question"]))
        for c in comments
        if c.author in context.trusted
        for m in read_markers(c.body, kind=ANSWER_KIND, project=project)
    }
    still_open = {q.number for q in open_questions(c.body for c in comments)}
    asked = asked_questions(comments, project=project, trusted=context.trusted)
    for question in asked.values():
        if question.number not in still_open:
            continue
        given = [
            (c, said)
            for c in comments
            if c.id > question.comment.id and (c.id, question.number) not in read
            for said in [answers_in(c.body, question.number)]
            if said is not None and c.author not in context.trusted - context.approvers
        ]
        for comment, _ in given[:-1]:
            marker = answer_marker(project, comment.id, question.number, question.finding_id, "old")
            result.replies.append(f"A later answer replaces this one.\n{marker}")
        if given:
            _apply(context, question, *given[-1], result)
    return result


def _apply(
    context: PrContext[GitHub],
    question: Asked,
    comment: Comment,
    said: list[str],
    result: Answered,
) -> None:
    """Act on one answer: record the choice, or say why it changes nothing."""
    number, finding_id = question.number, question.finding_id
    finding = result.ledger.get(finding_id)
    option, why = "none", ""
    if not is_approver_comment(comment, context.approvers):
        option = "ignored"
        why = f"That answer was ignored: {not_approver_reason(comment)}."
    elif len(said) != 1:
        why = f"Question {number} needs one of redesign, drop, accept or others first."
        result.again.append((number, why))
    elif said[0] == "accept" and finding.security:
        why = f"{finding_id} is about security and cannot be accepted."
        result.again.append((number, why))
    else:
        option = OTHERS if said[0] == "others first" else said[0]
        result.ledger = _choose(result.ledger, finding, option)
        why = f"Question {number}: you chose {said[0]}."
        if option != OTHERS:
            result.close.append(number)
    marker = answer_marker(context.project.id, comment.id, number, finding_id, option)
    result.replies.append(f"{why}\n{marker}")


def _choose(ledger: Ledger, finding: Finding, option: str) -> Ledger:
    """The findings with the owner's choice on this one. An accepted one becomes a risk."""
    # A question is only asked about a finding that says which part it is in.
    call = finding.part_call or PartCall(finding.id)
    ledger = _replace(ledger, replace(finding, part_call=replace(call, chosen=option)))
    if option == "accept":
        ledger = propose(ledger, finding.id, line(call.choice.get("harm")))
        ledger = ledger.move(finding.id, "dismissed", reply="Accepted by the owner.")
    return ledger


def _replace(ledger: Ledger, finding: Finding) -> Ledger:
    """The findings with this one in the place of the one with its id."""
    return Ledger(tuple(finding if f.id == finding.id else f for f in ledger.findings))


def show_answers(context: PrContext[GitHub], pr: int, result: Answered) -> None:
    """Strike out the answered questions and ask the others again, after the findings are saved."""
    if result.close:
        _strike(context, pr, result.close)
    for number, why in result.again:
        _ask_again(context, pr, number, why)


def withdraw_closed(context: PrContext[GitHub], pr: int, findings: Ledger) -> None:
    """Strike out the question on a finding that was closed, and move its choice to another open
    second problem of the same part when there is one."""
    if not any(f.part_call for f in findings.findings):
        return
    ledger = load_ledger(context.github, context.project, pr)
    comments = context.github.comments(pr)
    asked = asked_questions(comments, project=context.project.id, trusted=context.trusted)
    still_open = {q.number for q in open_questions(c.body for c in comments)}
    closed = [
        a
        for a in asked.values()
        if a.number in still_open and ledger.get(a.finding_id) not in holders(ledger.findings)
    ]
    if not closed:
        return
    _strike(context, pr, [a.number for a in closed])
    for question in closed:
        ledger = _hand_on(ledger, ledger.get(question.finding_id))
    save_ledger(context.github, pr=pr, ledger=ledger, project=context.project.id)
    ask_parts(context, pr)


def _hand_on(ledger: Ledger, gone: Finding) -> Ledger:
    """Give the choice of a closed finding to the next open second problem of its part."""
    call = gone.part_call
    if call is None or call.chosen not in ("", OTHERS):
        return ledger
    part = root(ledger.findings, gone)
    for other in ledger.findings:
        second = other.part_call
        if (
            second
            and second.second_of
            and other.id != gone.id
            and not second.choice
            and other.status not in CLOSED
            and root(ledger.findings, other) == part
        ):
            moved = replace(second, second_of=call.second_of, choice=call.choice)
            return _replace(ledger, replace(other, part_call=moved))
    return ledger


def hold_finding(
    context: PrContext[GitHub], pr: int, finding_id: str, reply: str, *, role: str | None
) -> Outcome:
    """Take the owner's choice back when the plan step cannot carry it out, and ask again."""
    outcome = Outcome()
    ledger = load_ledger(context.github, context.project, pr)
    try:
        finding = ledger.get(finding_id)
    except LedgerError as error:
        outcome.code = 1
        outcome.warn(str(error))
        return outcome
    comments = context.github.comments(pr)
    asked = asked_questions(comments, project=context.project.id, trusted=context.trusted)
    call = finding.part_call
    if role != "engineer" or finding_id not in asked or not call or not line(reply):
        outcome.code = 1
        outcome.warn(f"Only the engineer holds a chosen part question, with a reason: {finding_id}")
        return outcome
    if call.chosen not in ("redesign", "drop"):
        outcome.code = 1
        outcome.warn(f"The owner has not chosen redesign or drop for {finding_id}.")
        return outcome
    number = asked[finding_id].number
    held_back = _replace(ledger, replace(finding, part_call=replace(call, chosen="")))
    save_ledger(context.github, pr=pr, ledger=held_back, project=context.project.id)
    marker = f"<!-- harness-{HOLD_KIND} v1 project={context.project.id} question={number} -->"
    _ask_again(context, pr, number, f"{line(reply)}\n{marker}")
    return outcome


def part_numbers(context: PrContext[GitHub], number: int) -> set[int]:
    """The numbers of the questions about parts of a plan, which only the owner answers."""
    comments = context.github.comments(number)
    asked = asked_questions(comments, project=context.project.id, trusted=context.trusted)
    return {a.number for a in asked.values()}


def _body(
    context: PrContext[GitHub], number: int, finding: Finding, findings: tuple[Finding, ...]
) -> str:
    """The comment that asks about a second problem."""
    call = finding.part_call or PartCall(finding.id)
    by_id = {f.id: f for f in findings}
    named = [by_id[i] for i in (call.second_of, finding.id) if i in by_id]
    words = {f.id: (f.plain.in_short if f.plain else "") or f.evidence for f in named}
    text = question_text(number, finding.id, call, security=finding.security, problems=words)
    project = context.project.id
    counted = question_comment([], new=1, step="plan", project=project)
    marker = f"<!-- harness-part v1 project={project} question={number} finding={finding.id} -->"
    return f"{text}\n\n{counted}\n{marker}"


def _strike(context: PrContext[GitHub], pr: int, numbers: list[int]) -> None:
    """Strike out these questions wherever they were asked."""
    for old in context.github.comments(pr):
        if old.author in context.trusted and "<!-- harness-part v1" in old.body:
            body = strike_out(old.body, numbers)
            if body != old.body:
                context.github.update_comment(old.id, body)


def _ask_again(context: PrContext[GitHub], pr: int, number: int, why: str) -> None:
    """Show the question under its number again, with the reason."""
    findings = load_ledger(context.github, context.project, pr).findings
    comments = context.github.comments(pr)
    asked = asked_questions(comments, project=context.project.id, trusted=context.trusted)
    question = next(a for a in asked.values() if a.number == number)
    finding = next(f for f in findings if f.id == question.finding_id)
    body = _body(context, number, finding, findings)
    marked = f"finding={finding.id} -->"
    for old in comments:
        ours = old.author in context.trusted and f"question={number} {marked}" in old.body
        if ours and "~~" in old.body:
            context.github.update_comment(old.id, body)
    context.github.add_labels(pr, [NEEDS_HUMAN_LABEL])
    post_team(context.github, pr, your_turn(f"{why}\n\n{body}") if why else working(body))


def part_choices(context: PrContext[GitHub], comments: list[Comment]) -> Choices:
    """What the owner's answers on this PR still ask of the team."""
    return choices(comments, project=context.project.id, trusted=context.trusted)


def files_of_a_drop(context: PrContext[GitHub], pr: int) -> list[str]:
    """The specs and product pages of the PR, which the plan step may change to drop a part."""
    if not part_choices(context, context.github.comments(pr)).dropping:
        return []
    changed = context.github.changed_files(pr)
    return [path for path in changed if path.startswith(DROP_FOLDERS)]


def redesign_problems(findings: tuple[Finding, ...], plans: str) -> list[str]:
    """The redesigned parts the plan does not say anything about."""
    section = re.search(r"^## Redesigned parts$(.*?)(?=^## |\Z)", plans, re.MULTILINE | re.DOTALL)
    said = section.group(1) if section else ""
    return [
        f'The plan does not say under "Redesigned parts" what the new design of {f.id} replaces.'
        for f in findings
        if f.part_call
        and f.part_call.chosen == "redesign"
        and not re.search(rf"^- {f.id}: \S", said, re.MULTILINE)
    ]
