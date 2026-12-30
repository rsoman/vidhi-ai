"""What the owner's choice about a part lets the plan step change, and what it asks of it."""

import re
from pathlib import Path

from vidhi.core.context import PrContext
from vidhi.core.github import Comment, GitHub
from vidhi.core.ledger import Finding
from vidhi.core.parts import Choices, choices
from vidhi.services.plan_refusal import plan_of
from vidhi.services.plan_work import criteria_problems, work_on

# Where a drop may change files besides the plan.
SPEC_FOLDERS = ("specs/", "docs/product/")


def part_choices(context: PrContext[GitHub], comments: list[Comment]) -> Choices:
    """What the owner's answers on this PR still ask of the team."""
    return choices(comments, project=context.project.id, trusted=context.trusted)


def files_opened_for_the_spec(context: PrContext[GitHub], pr: int) -> list[str]:
    """The folders of specs and product pages, which only a plan run with a reason may change."""
    comments = context.github.comments(pr)
    if not (part_choices(context, comments).dropping or work_on(context, comments)):
        return []
    return list(SPEC_FOLDERS)


def part_problems(
    context: PrContext[GitHub],
    pr: int,
    repo: Path,
    findings: tuple[Finding, ...],
    changed: list[str],
) -> list[str]:
    """What is wrong with what the plan run did about the owner\'s choices and the criteria."""
    specs = [path for path in context.github.changed_files(pr) if path.startswith("specs/")]
    plans = [plan_of(repo, spec) for spec in specs]
    text = "\n".join(plan.read_text(encoding="utf-8") for plan in plans if plan)
    dropping = part_choices(context, context.github.comments(pr)).dropping
    problems = _redesign_problems(findings, text) + _drop_problems(context, pr, changed)
    return problems + criteria_problems(context, pr, repo, dropping=dropping)


def _redesign_problems(findings: tuple[Finding, ...], plans: str) -> list[str]:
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


def _drop_problems(context: PrContext[GitHub], pr: int, changed: list[str]) -> list[str]:
    """What a plan run that drops a part has not done."""
    dropping = part_choices(context, context.github.comments(pr)).dropping
    if not dropping or any(path.startswith("specs/") for path in changed):
        return []
    return ["The owner chose to drop a part, but the plan step did not change the spec."]
