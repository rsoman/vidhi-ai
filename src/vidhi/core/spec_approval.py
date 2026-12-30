"""Which approvals of a spec count, what each was given for, and what changed since."""

from dataclasses import dataclass

from vidhi.core.ac_coverage import SPEC_FILE, criterion_blocks
from vidhi.core.commands import APPROVE_SPEC, REVISE_PLAN, is_command
from vidhi.core.github import Comment
from vidhi.core.markers import read_markers
from vidhi.core.next_step import Stop
from vidhi.core.owner import is_approver_comment
from vidhi.core.parts import choices


def counting_approvals(
    comments: list[Comment], *, project: str, trusted: frozenset[str], approvers: frozenset[str]
) -> list[Comment]:
    """The approvers' own spec approvals, without those the harness answered as posted too early."""
    answered = {
        int(marker.fields["comment"])
        for comment in comments
        if comment.author in trusted
        for marker in read_markers(comment.body, kind="command", project=project)
    }
    lapsed = choices(comments, project=project, trusted=trusted).spec_lapse
    return [
        comment
        for comment in comments
        if comment.id not in answered
        and comment.id > lapsed
        and is_command(comment.body, APPROVE_SPEC.word)
        and is_approver_comment(comment, approvers)
    ]


def too_early(open_ids: list[str]) -> str:
    """The reply to an approval that QA's review overtook with these findings open."""
    are, they = ("is", "it is") if len(open_ids) == 1 else ("are", "they are")
    return (
        f"Your approval came before QA's review finished, and {', '.join(open_ids)} {are} open. "
        f"Approve again with `{APPROVE_SPEC.word}` once {they} answered."
    )


@dataclass(frozen=True)
class Noted:
    """What an approval was given for: the commit, and the specs the PR changed then."""

    head: str
    specs: tuple[str, ...]


def noted(approval: Comment, what: Noted, *, project: str) -> str:
    """The comment that records the commit an approval was given for."""
    return (
        f"Noted: `{APPROVE_SPEC.word}` from {approval.author} approves the criteria as they are at "
        f"commit {what.head}.\n"
        f"<!-- harness-spec-pin v1 project={project} approval={approval.id} head={what.head} "
        f"specs={','.join(what.specs)} -->"
    )


def noted_commits(
    comments: list[Comment], *, project: str, trusted: frozenset[str]
) -> dict[int, Noted]:
    """What was noted for each approval, by the approval's comment id."""
    return {
        int(marker.fields["approval"]): Noted(
            str(marker.fields["head"]), tuple(str(marker.fields["specs"]).split(","))
        )
        for comment in comments
        if comment.author in trusted
        for marker in read_markers(comment.body, kind="spec-pin", project=project)
    }


@dataclass(frozen=True)
class SpecVersions:
    """One spec's text when it was approved and now, "" when it did not exist."""

    path: str
    approved: str
    now: str


def criteria_changes(specs: list[SpecVersions]) -> str:
    """Each criterion that was changed, added or removed, with its old and new text."""
    changes: list[str] = []
    for spec in specs:
        before, now = _criteria(spec.approved), _criteria(spec.now)
        found = SPEC_FILE.match(spec.path)
        # With one spec the number alone says which criterion is meant.
        of_spec = f"spec {found.group(1)} " if found and len(specs) > 1 else ""
        for number in sorted(before.keys() | now.keys()):
            change = _change(f"{of_spec}AC{number}", before.get(number), now.get(number))
            if change:
                changes.append(change)
    return "\n\n".join(changes)


def _criteria(text: str) -> dict[int, str]:
    """Each criterion's words by its number, with single spaces."""
    return {number: " ".join(words.split()) for number, words in criterion_blocks(text).items()}


def _change(name: str, before: str | None, now: str | None) -> str:
    """What happened to one criterion, "" when nothing did."""
    if before == now:
        return ""
    if before is None:
        return f"{name} was added after your approval.\n- Now: {now}"
    if now is None:
        return f"{name} was removed after your approval.\n- Before: {before}"
    return f"{name} changed after your approval.\n- Before: {before}\n- Now: {now}"


def approve_again(changes: str, *, plan_approved: bool = False, tested: bool = False) -> Stop:
    """The stop when criteria changed after the approval; says when an approved plan stays."""
    action = f"Comment `{APPROVE_SPEC.word}` to approve the criteria as they are now."
    why = changes
    if plan_approved:
        why += "\n\nThe approved plan stays."
        if not tested:
            why += f" Comment `{REVISE_PLAN.word}` if it has to change."
    return Stop((action,), why, then="itself")
