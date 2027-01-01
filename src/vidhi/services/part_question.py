"""Writes the comment that asks about a second problem in one part of a plan."""

from vidhi.core.context import PrContext
from vidhi.core.github import GitHub
from vidhi.core.ledger import Finding
from vidhi.core.parts import PartCall, Problem, part_question
from vidhi.core.question_layout import Post, comment, ticket_name


def part_body(
    context: PrContext[GitHub],
    pr: int,
    number: int,
    finding: Finding,
    findings: tuple[Finding, ...],
) -> str:
    """The comment that asks about a second problem."""
    call = finding.part_call or PartCall(finding.id)
    by_id = {f.id: f for f in findings}
    named = [by_id[i] for i in (call.second_of, finding.id) if i in by_id]
    problems = {f.id: _problem(f) for f in named}
    question, harm, closing = part_question(
        number, finding.id, call, security=finding.security, problems=problems
    )
    project = context.project.id
    where = ticket_name(context.github.ticket_title(pr), pr)
    post = Post("plan", project, where, new=1, details=harm, closing=closing)
    marker = f"<!-- harness-part v1 project={project} question={number} finding={finding.id} -->"
    return f"{comment([question], post)}\n{marker}"


def _problem(finding: Finding) -> Problem:
    """A finding in plain words, and what happens today as its example."""
    plain = finding.plain
    words = (plain.in_short if plain else "") or finding.evidence
    return Problem(words, plain.what_happens if plain else "")
