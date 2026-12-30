"""Which findings belong to one part of a plan, which wait for the owner's choice, and what a
challenge left out about them.
"""

from collections.abc import Sequence

from vidhi.core.ledger import CLOSED, Finding
from vidhi.core.parts import OTHERS, choice_problems, line
from vidhi.core.risks import harm_refusal
from vidhi.core.steps import PLAN_CHALLENGE

# The part starts again after one of these choices.
STARTS_AGAIN = ("redesign", "drop")


def root(findings: Sequence[Finding], finding: Finding) -> str:
    """The id of the first finding in this finding's part."""
    by_id = {f.id: f for f in findings}
    seen = {finding.id}
    while finding.part_call and finding.part_call.second_of in by_id:
        finding = by_id[finding.part_call.second_of]
        if finding.id in seen:
            break
        seen.add(finding.id)
    return finding.id


def holders(findings: Sequence[Finding]) -> list[Finding]:
    """The second problems whose choice the owner has not made yet."""
    return [
        f
        for f in findings
        if f.part_call
        and f.part_call.choice
        and f.part_call.chosen in ("", OTHERS)
        and f.status not in CLOSED
    ]


def held(findings: Sequence[Finding]) -> set[str]:
    """The findings the team leaves alone because their part waits for the owner."""
    waiting = {root(findings, f) for f in holders(findings)}
    return {
        f.id
        for f in findings
        if f.step == PLAN_CHALLENGE and f.status not in CLOSED and root(findings, f) in waiting
    }


def challenge_problems(findings: Sequence[Finding], new: Sequence[str]) -> list[str]:
    """What a challenge did not say about the parts of its new findings."""
    problems: list[str] = []
    for index, finding in enumerate(findings):
        if finding.id in new:
            problems += _problems(findings[:index], finding)
    return problems


def _problems(earlier: Sequence[Finding], finding: Finding) -> list[str]:
    """What is wrong with what is said about one new finding, given those before it."""
    call, name = finding.part_call, finding.id
    if call is None:
        return [f"The plan challenge does not say whether {name} is a second problem."]
    if not call.second_of:
        return [f"{name} is not a second problem, so it takes no choice."] if call.choice else []
    first = next((f for f in earlier if f.id == call.second_of), None)
    wrong = f"{name} cannot be a second problem after {call.second_of}"
    if first is None or first.step != PLAN_CHALLENGE or _rejected(first):
        return [f"{wrong}: it is not an earlier plan finding that stands."]
    everything = [*earlier, finding]
    part = [f for f in earlier if root(everything, f) == root(everything, first)]
    if any(f.part_call and f.part_call.chosen in STARTS_AGAIN for f in part):
        return [f"{wrong}: that part was redesigned or dropped since."]
    if holders(part):
        return [f"{name} joins an open question, so it takes no choice."] if call.choice else []
    if not call.choice:
        return [f"{name} is a second problem in {call.part} and has no choice for the owner."]
    problems = choice_problems(name, call.choice, security=finding.security)
    refused = "" if finding.security else harm_refusal(line(call.choice.get("harm")))
    if refused:
        problems.append(f"The question on {name} cannot offer accept: {refused}.")
    return problems


def _rejected(finding: Finding) -> bool:
    """Whether the owner agreed that the finding was wrong."""
    return finding.status == "dismissed" and not finding.harm
