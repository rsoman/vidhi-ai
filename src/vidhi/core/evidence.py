"""Evidence check (plan "Keeping the loop deterministic", spec 002 AC16, AC19).

Reviewer and QA findings pass through admit() before they are posted. A finding may block only
with evidence; otherwise it is posted as non-blocking with a note saying why. Scripts, not the
agents, make this call, so the same finding always gets the same answer.
"""

from dataclasses import replace

from vidhi.core.ledger import Finding


def admit(
    finding: Finding, *, round_number: int, changed: dict[str, list[tuple[int, int]]]
) -> Finding:
    """Return the finding as it will be posted: blocking only if every rule below allows it.

    changed maps each file to the line ranges the fixes changed since the previous review.
    """
    if not finding.blocking:
        return finding
    reason = _downgrade_reason(finding, round_number, changed)
    if reason is None:
        return finding
    note = f"Posted as non-blocking: {reason}."
    return replace(finding, blocking=False, note=f"{finding.note} {note}".strip())


def _downgrade_reason(
    finding: Finding, round_number: int, changed: dict[str, list[tuple[int, int]]]
) -> str | None:
    """Why a blocking finding may not block, or None if it may (plan "Evidence check").

    In order: it cites no rule, AC or decision record; its confidence is low; it claims a bug with
    no repro; or, from round 2, it is on lines the fixes did not touch and is neither a proven bug
    nor a security problem ("no moving goalposts"). The first reason found is the one recorded.
    """
    if not finding.rule:
        return "no rule, AC or decision record cited"
    if finding.confidence == "low":
        return "low confidence"
    if finding.bug and not finding.repro:
        return "bug claimed without a repro (concrete input or failing test)"
    if round_number >= 2 and not _on_changed_lines(finding, changed):
        proven_bug = finding.bug and finding.repro
        if not (proven_bug or finding.security):
            return "round 2 finding on untouched code"
    return None


def _on_changed_lines(finding: Finding, changed: dict[str, list[tuple[int, int]]]) -> bool:
    """Whether the finding's lines overlap any line range the fixes changed in its file.

    Two ranges overlap when each starts before the other ends. A finding with no file or line cannot
    be shown to be on changed code, so it counts as untouched.
    """
    if finding.file is None or finding.line_start is None:
        return False
    end = finding.line_end or finding.line_start
    return any(
        start <= end and finding.line_start <= stop for start, stop in changed.get(finding.file, [])
    )
