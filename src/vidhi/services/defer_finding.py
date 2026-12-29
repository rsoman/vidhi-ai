"""An approver's /defer: the finding becomes an issue of its own and is put off."""

from vidhi.core.architecture_review import defuse_report
from vidhi.core.commands import DEFER, REVISE_PLAN
from vidhi.core.constants import FOLLOW_UP_LABEL
from vidhi.core.context import PrContext
from vidhi.core.github import Comment, GitHub
from vidhi.core.issue_shape import write_body
from vidhi.core.ledger import CLOSED, Deferral, Finding, Ledger
from vidhi.core.markers import read_markers
from vidhi.core.next_step import dismiss, one_line
from vidhi.core.owner import is_approver_comment, not_approver_reason
from vidhi.core.plain_words import PlainWords
from vidhi.core.steps import PLAN_CHALLENGE

KIND = "deferred"


def defer_reply(
    context: PrContext[GitHub],
    pr: int,
    ledger: Ledger,
    comment: Comment,
    deferrals: list[Deferral],
) -> tuple[Ledger, str]:
    """Open an issue for each finding named and put it off, or say why not. Returns the list and
    one reply."""
    if not is_approver_comment(comment, context.approvers):
        return ledger, (
            f"Ignored `{DEFER.word}` from {comment.author} ({not_approver_reason(comment)}): "
            "only an approver can put a finding off."
        )
    lines: list[str] = []
    for deferral in deferrals:
        refusal = _refusal(ledger, deferral.finding_id)
        if refusal:
            lines.append(f"`{DEFER.word}` changed nothing: {refusal}")
            continue
        finding = ledger.get(deferral.finding_id)
        issue = _issue_for(context, pr, finding, deferral.reason)
        ledger = ledger.defer(finding.id, by=comment.author, issue=issue)
        lines.append(f"{finding.id} is put off: #{issue}.")
    return ledger, "\n".join(lines)


def _refusal(ledger: Ledger, finding_id: str) -> str:
    """Why this finding cannot be put off, or "" when it can."""
    if not finding_id:
        return f"name the finding, for example `{DEFER.word} R5`."
    findings = {finding.id: finding for finding in ledger.findings}
    finding = findings.get(finding_id)
    if finding is None:
        left = ", ".join(f.id for f in ledger.findings if f.status not in CLOSED) or "none"
        return f"this PR has no finding {finding_id}. Findings still open: {left}."
    if finding.status in CLOSED:
        return f"{finding_id} is {finding.status}."
    if finding.step == PLAN_CHALLENGE:
        return (
            f"{finding_id} is a plan finding, so it cannot be put off. Comment "
            f"`{REVISE_PLAN.word}` to have the plan changed. {dismiss(finding_id)}"
        )
    return ""


def _issue_for(context: PrContext[GitHub], pr: int, finding: Finding, reason: str) -> int:
    """The issue for this finding, opened once even when an earlier try did not finish."""
    project = context.project.id
    for issue in context.github.labeled_issues(FOLLOW_UP_LABEL, "all"):
        marks = read_markers(issue.body, kind=KIND, project=project)
        if any(
            m.fields.get("pr") == str(pr) and m.fields.get("finding") == finding.id for m in marks
        ):
            return issue.number
    body = _issue_body(pr, finding, reason)
    body += f"\n\n<!-- harness-{KIND} v1 project={project} pr={pr} finding={finding.id} -->"
    words = finding.plain or PlainWords()
    title = defuse_report(words.title) or f"{finding.id} from PR #{pr}: {one_line(finding)}"
    return context.github.create_issue(title[:120], body, [FOLLOW_UP_LABEL])


def _issue_body(pr: int, finding: Finding, reason: str) -> str:
    """Every part of the issue: the reviewer's plain words, then what an engineer needs."""
    notes = [f"Left from PR #{pr}, finding {finding.id}.", "", finding.evidence]
    if finding.file:
        place = finding.file
        if finding.line_start:
            place += f", line {finding.line_start}"
        notes += ["", f"Where: {place}"]
    if reason:
        notes += ["", f"Why later: {reason}"]
    words = (finding.plain or PlainWords()).by_part()
    return write_body({name: defuse_report(text) for name, text in words.items()}, "\n".join(notes))
