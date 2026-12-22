"""Decides whether a review finding may block, so the same finding always gets the same answer."""

from dataclasses import replace

from vidhi.core.ledger import Finding


def admit(
    finding: Finding, *, round_number: int, changed: dict[str, list[tuple[int, int]]]
) -> Finding:
    """The finding as it will be posted. changed gives the lines the fixes changed in each file."""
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
    """Why a finding may not block, or None if it may."""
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
    """Whether the finding points at lines the fixes changed."""
    if finding.file is None or finding.line_start is None:
        return False
    end = finding.line_end or finding.line_start
    return any(
        start <= end and finding.line_start <= stop for start, stop in changed.get(finding.file, [])
    )
