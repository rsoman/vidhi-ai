"""Turns chosen findings of an architecture report into issues, with /raise A2 A5."""

from vidhi.core.architecture_report import FindingBlock, parse_report, without_plain_words
from vidhi.core.architecture_review import RAISED_KIND, REVIEW_KIND, parse_raise, quote_finding
from vidhi.core.constants import ARCHITECTURE_REVIEW_LABEL
from vidhi.core.context import PrContext
from vidhi.core.github import ArchitectureGitHub, Comment, Issue
from vidhi.core.issue_shape import write_body
from vidhi.core.markers import read_markers
from vidhi.core.outcome import Outcome
from vidhi.core.owner import is_approver_comment
from vidhi.core.plain_words import words_of_report


def raise_findings(context: PrContext[ArchitectureGitHub], issue: int, comment: Comment) -> Outcome:
    """Open an issue for each finding an approver names, and answer on the report."""
    outcome = Outcome()
    ids = parse_raise(comment.body)
    if ids is None or not is_approver_comment(comment, context.approvers):
        outcome.say("Not an approver's /raise: nothing to do.")
        return outcome
    report = context.github.issue(issue)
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
            made = _make_issue(context, issue, findings[finding_id])
            lines.append(
                f"{finding_id} raised as #{made}.\n"
                f"<!-- harness-{RAISED_KIND} v1 project={context.project.id} "
                f"finding={finding_id} issue={made} -->"
            )
    _answer(context, issue, lines)
    return outcome


def _is_finished_report(context: PrContext[ArchitectureGitHub], report: Issue) -> bool:
    """Whether the issue is a finished report written by a trusted account. The label alone proves
    nothing.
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


def _make_issue(context: PrContext[ArchitectureGitHub], report: int, finding: FindingBlock) -> int:
    """Open the issue for one finding of the report and give its number."""
    words = words_of_report(finding.fields)
    title = quote_finding(words.title) or (
        f"{quote_finding(finding.title)} (architecture review #{report}, {finding.id})"
    )
    parts = {name: quote_finding(text) for name, text in words.by_part().items()}
    notes = _notes(report, finding.id, quote_finding(without_plain_words(finding.text + "\n")))
    return context.github.create_issue(title[:120], write_body(parts, notes), [])


def _notes(report: int, finding_id: str, quoted: str) -> str:
    """The technical notes of a raised issue: where it came from and the finding, quoted."""
    quote = "\n".join(f"> {line}" for line in quoted.strip().splitlines())
    return (
        f"Raised from the architecture review in #{report}, finding {finding_id}.\n\n"
        f"{quote}\n\n"
        "The report advises; nothing here is blocking until an approver decides to act on it."
    )


def _answer(context: PrContext[ArchitectureGitHub], issue: int, lines: list[str]) -> None:
    """Post the one answer on the report."""
    context.github.create_comment(issue, "\n".join(lines))
