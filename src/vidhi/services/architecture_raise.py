"""Turning findings of an architecture report into issues, one step: `/raise A2 A5`.

Findings the owner does not pick stay in the report and are checked again at the next review.
"""

from vidhi.core.architecture_report import parse_report
from vidhi.core.architecture_review import RAISED_KIND, REVIEW_KIND, parse_raise, quote_finding
from vidhi.core.constants import ARCHITECTURE_REVIEW_LABEL
from vidhi.core.context import PrContext
from vidhi.core.github import ArchitectureGitHub, Comment, ReportIssue
from vidhi.core.markers import read_markers
from vidhi.core.outcome import Outcome
from vidhi.core.owner import is_approver_comment


def raise_findings(context: PrContext[ArchitectureGitHub], issue: int, comment: Comment) -> Outcome:
    """Make one issue for each finding the approver's comment names, and answer on the report.

    How:
    1. the comment must be an approver's own `/raise` first line, on a report issue that a trusted
       account wrote and that finished; anything else does nothing and says nothing on GitHub;
    2. for each id: not in the report is named in the answer; already raised is pointed to its
       issue (found from the markers of earlier answers); otherwise the issue is created from the
       finding, quoted safely (quote_finding), with a link back to the report;
    3. one answer lists what happened and carries a marker per issue made.
    """
    outcome = Outcome()
    ids = parse_raise(comment.body)
    if ids is None or not is_approver_comment(comment, context.approvers):
        outcome.say("Not an approver's /raise: nothing to do.")
        return outcome
    report = context.github.get_issue(issue)
    if not _is_finished_report(context, report):
        outcome.say(f"Issue {issue} is not a finished architecture report: nothing to do.")
        return outcome
    if not ids:
        _answer(context, issue, ["Name the findings to raise, for example `/raise A2 A5`."])
        return outcome
    findings = {f.id: f for f in parse_report(report.body).findings}
    raised = _raised(context, issue)
    lines: list[str] = []
    for finding_id in dict.fromkeys(ids):
        if finding_id not in findings:
            lines.append(f"{finding_id} is not a finding in this report.")
        elif finding_id in raised:
            lines.append(f"{finding_id} was already raised as #{raised[finding_id]}.")
        else:
            block = findings[finding_id]
            made = context.github.create_issue(
                f"{quote_finding(block.title)} (architecture review #{issue}, {finding_id})",
                _issue_body(issue, finding_id, quote_finding(block.text)),
                [],
            )
            lines.append(
                f"{finding_id} raised as #{made}.\n"
                f"<!-- harness-{RAISED_KIND} v1 project={context.project.id} "
                f"finding={finding_id} issue={made} -->"
            )
    _answer(context, issue, lines)
    return outcome


def _is_finished_report(context: PrContext[ArchitectureGitHub], report: ReportIssue) -> bool:
    """Whether the issue is a report a trusted account wrote and the review completed.

    The label is no proof (anyone who can triage adds it); who wrote the body is.
    """
    marks = read_markers(report.body, kind=REVIEW_KIND, project=context.project.id)
    return (
        ARCHITECTURE_REVIEW_LABEL in report.labels
        and report.author in context.trusted
        and bool(marks)
        and marks[0].fields["state"] == "complete"
    )


def _raised(context: PrContext[ArchitectureGitHub], issue: int) -> dict[str, int]:
    """Finding id to the issue number made for it, from the trusted answers on the report."""
    found: dict[str, int] = {}
    for comment in context.github.comments(issue):
        if comment.author not in context.trusted:
            continue
        for mark in read_markers(comment.body, kind=RAISED_KIND, project=context.project.id):
            found[str(mark.fields["finding"])] = int(mark.fields["issue"])
    return found


def _issue_body(report: int, finding_id: str, quoted: str) -> str:
    """The text of an issue made from a finding: where it came from and the finding, quoted."""
    quote = "\n".join(f"> {line}" for line in quoted.splitlines())
    return (
        f"Raised from the architecture review in #{report}, finding {finding_id}.\n\n"
        f"{quote}\n\n"
        "The report advises; nothing here is blocking until an approver decides to act on it."
    )


def _answer(context: PrContext[ArchitectureGitHub], issue: int, lines: list[str]) -> None:
    """Post the one answer on the report."""
    context.github.create_comment(issue, "\n".join(lines))
