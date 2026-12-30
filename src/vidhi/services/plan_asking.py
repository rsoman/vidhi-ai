"""A plan run that stopped to ask choices, or could not make the change: it is not a finished plan,
and a run that asked may only change plans.
"""

from pathlib import Path

from vidhi.adapters.git import run_git
from vidhi.core.constants import CONFLICTS_VARIABLE
from vidhi.core.context import PrContext
from vidhi.core.github import GitHub
from vidhi.core.outcome import Outcome
from vidhi.services.choices import waiting_choices
from vidhi.services.gate_input import GateInput
from vidhi.services.part_plan import files_opened_for_the_spec, part_choices
from vidhi.services.plan_refusal import PLANS_FOLDER, refuse_plan
from vidhi.services.plan_work import changed_criteria, nothing_to_plan, start_work

# How the run record names a plan run that wrote no finished plan.
ASKED = "asked"


def asked_choices(context: PrContext[GitHub], pr: int, *, since: int) -> bool:
    """Whether choices were kept back since this comment."""
    kept = waiting_choices(context, context.github.comments(pr))
    return any(one.comment > since for one in kept)


def ended_as(gate: GateInput, *, since: int, ended: str, checked: Outcome | None) -> str:
    """How the run record names the end of a run."""
    if checked and checked.code:
        return "error"
    if ended != "ok" or gate.step != "plan":
        return ended
    asked = asked_choices(gate.context, gate.pr, since=since)
    return ASKED if asked or nothing_to_plan(gate.context, gate.pr) else ended


def open_for_spec_change(gate: GateInput, repo: Path | None, env: dict[str, str]) -> None:
    """Let a plan run with a reason to change the spec write it and the product pages."""
    if gate.step != "plan":
        return
    if repo:
        part = part_choices(gate.context, gate.context.github.comments(gate.pr))
        start_work(gate.context, gate.pr, repo, part_answered=part.due or part.dropping)
    opened = files_opened_for_the_spec(gate.context, gate.pr)
    if opened:
        env[CONFLICTS_VARIABLE] = "\n".join(opened)


def check_asking(context: PrContext[GitHub], pr: int, repo: Path, *, before: str) -> Outcome:
    """Check the run changed only what it may, and no criterion."""
    problems = [
        f"The plan step may only change plans, but it changed {path}."
        for path in run_git(repo, "diff", "--name-only", before).splitlines()
        if not path.startswith(PLANS_FOLDER)
    ]
    problems += [
        f"AC{number} may not change while a choice is still open."
        for number in sorted(changed_criteria(repo, before))
    ]
    return refuse_plan(context, pr, [], problems) if problems else Outcome()
