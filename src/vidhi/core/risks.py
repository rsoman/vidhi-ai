"""The rules of a proposed risk: a real problem in a plan that is offered to the owner to accept,
with one line that says what goes wrong. Holds the harm line, the plan's list and the risk list
comment.
"""

import re
from collections.abc import Iterable, Mapping
from dataclasses import replace

from vidhi.core.commands import APPROVE_PLAN, DISMISS, UPHOLD
from vidhi.core.github import Comment
from vidhi.core.ledger import Finding, Ledger, LedgerError
from vidhi.core.markers import read_markers
from vidhi.core.steps import PLAN_CHALLENGE
from vidhi.core.team_github import text_refusal

# The most characters a harm line may have.
MAX_HARM = 150
# The hidden line of the comment that lists the proposed risks.
LIST_KIND = "risks"
# The plan's list of risks: from its heading to the next heading, and one line of it.
PLAN_LIST = re.compile(r"^##\s+Accepted risks\s*$(.*?)(?=^##\s|\Z)", re.MULTILINE | re.DOTALL)
PLAN_LINE = re.compile(r"^[-*]\s+(P\d+):[ \t]*(.*?)\s*$", re.MULTILINE)


def only_approver(finding_id: str) -> str:
    """What the team is told when it tries to settle a proposed risk itself."""
    return (
        f"Only an approver accepts a risk, with `{APPROVE_PLAN.word}` or "
        f"`{DISMISS.word} {finding_id}`."
    )


def harm_refusal(harm: str) -> str:
    """Why this harm line cannot be used, or ""."""
    if not harm.strip():
        return "the harm line is empty"
    if "\n" in harm.strip() or "\r" in harm.strip():
        return "the harm line is more than one line"
    if len(harm.strip()) > MAX_HARM:
        return f"the harm line is longer than {MAX_HARM} characters"
    # The harness posts the line under its own name, so it may hold nothing the harness reads.
    hidden = "The text holds a hidden line that only the harness writes." if "<!--" in harm else ""
    return text_refusal(harm) or hidden


def propose(ledger: Ledger, finding_id: str, harm: str) -> Ledger:
    """A new list in which the finding is offered to the owner as a risk."""
    finding = ledger.get(finding_id)
    reason = _not_offerable(finding) or harm_refusal(harm)
    if reason:
        raise LedgerError(f"{finding_id} cannot be proposed as a risk: {reason}")
    offered = replace(
        finding, status="proposed", harm=harm.strip(), history=(*finding.history, finding.status)
    )
    return _with(ledger, offered)


def _not_offerable(finding: Finding) -> str:
    """Why this finding can never be, or cannot now be, a risk, or ""."""
    if finding.step != PLAN_CHALLENGE:
        return "it is not a plan finding"
    if finding.security:
        return "it is marked as about security"
    if "upheld" in (finding.status, *finding.history):
        return "it was upheld"
    if finding.status not in ("open", "accepted"):
        return f"it is {finding.status}"
    return ""


def mark_security(ledger: Ledger, finding_id: str) -> Ledger:
    """A new list in which the finding is about security, so it is no longer offered as a risk."""
    finding = ledger.get(finding_id)
    if finding.step != PLAN_CHALLENGE:
        raise LedgerError(f"{finding_id} is not a plan finding")
    if finding.status == "proposed":
        finding = replace(finding, status="open", history=(*finding.history, "proposed"))
    return _with(ledger, replace(finding, security=True))


def _with(ledger: Ledger, changed: Finding) -> Ledger:
    """A new list with this finding in place of the one with its id."""
    return Ledger(tuple(changed if f.id == changed.id else f for f in ledger.findings))


def plan_risk_problems(plan_text: str, findings: Iterable[Finding]) -> list[str]:
    """What is wrong with the plan's list of risks."""
    section = PLAN_LIST.search(plan_text)
    listed = dict(PLAN_LINE.findall(section.group(1))) if section else {}
    ours = [f for f in findings if f.step == PLAN_CHALLENGE]
    risks = [f for f in ours if f.status == "proposed" or f.is_accepted_risk]
    problems = [
        f'The plan does not list the risk {f.id} with its harm line. Add it under "Accepted risks".'
        for f in risks
        if listed.get(f.id) != f.harm
    ]
    # A risk that was since marked fixed may stay in the list.
    allowed = {f.id for f in risks} | {f.id for f in ours if f.status == "resolved"}
    problems += [
        f'The plan lists {name} under "Accepted risks", but it is not a risk. Take the line out.'
        for name in listed
        if name not in allowed
    ]
    return problems


def listed_ids(
    comments: list[Comment], *, project: str, trusted: frozenset[str], before: int | None = None
) -> frozenset[str]:
    """The risks in the latest risk list, or in the latest one posted before this comment."""
    for comment in reversed(comments):
        if comment.author not in trusted or (before is not None and comment.id >= before):
            continue
        markers = read_markers(comment.body, kind=LIST_KIND, project=project)
        if markers:
            return frozenset(str(markers[-1].fields["ids"]).split(","))
    return frozenset()


def risk_list(project: str, risks: list[Finding], views: Mapping[str, str]) -> str:
    """The comment that shows each proposed risk and how the owner answers."""
    lines = ["The engineer proposes these as risks that are not worth handling.", ""]
    for finding in risks:
        view = views.get(finding.id) or "no view"
        lines.append(f"- {finding.id}: {finding.harm}")
        lines.append("  The lead engineer: " + view.replace("\n", "\n  "))
    handled = ", ".join(f"`{UPHOLD.word} {f.id}`" for f in risks)
    ids = ",".join(f.id for f in risks)
    lines += [
        "",
        f"`{APPROVE_PLAN.word}` accepts them all. To have one handled, comment {handled}.",
        f"<!-- harness-{LIST_KIND} v1 project={project} ids={ids} -->",
    ]
    return "\n".join(lines)


def not_shown(ids: Iterable[str]) -> str:
    """The reply to an approval that came before these risks were listed."""
    names = sorted(ids)
    subject = f"risk {names[0]} was" if len(names) == 1 else f"risks {', '.join(names)} were"
    return (
        f"This approval does not count: the {subject} not in the list you were shown. Read the "
        f"new list and comment `{APPROVE_PLAN.word}`."
    )
