"""The approver's `/root <id> <step>` comment: it changes the root step of a finding."""

from vidhi.core.github import Comment
from vidhi.core.ledger import Ledger, LedgerError
from vidhi.core.owner import is_approver_comment, not_approver_reason
from vidhi.core.root_steps import BY_APPROVER, ROOT_STEPS, RootCommand, parse_root


def latest_roots(comments: list[Comment], approvers: frozenset[str]) -> dict[str, int]:
    """For each finding id, the comment id of the newest waiting `/root` an approver wrote."""
    latest: dict[str, int] = {}
    for comment in comments:
        root = parse_root(comment.body)
        if root is not None and is_approver_comment(comment, approvers):
            latest[root.finding_id] = comment.id
    return latest


def root_reply(
    ledger: Ledger,
    comment: Comment,
    root: RootCommand,
    approvers: frozenset[str],
    latest: dict[str, int],
) -> tuple[Ledger, str]:
    """The ledger after one `/root` comment, and the reply to it.

    Anyone but an approver writing themselves changes nothing. A newer `/root` on the same
    finding replaces this one. A wrong id or step changes nothing and the reply lists the right
    ones.
    """
    written = "`" + " ".join(part for part in ("/root", root.finding_id, root.step) if part) + "`"
    if not is_approver_comment(comment, approvers):
        return ledger, (
            f"Ignored {written} from {comment.author} ({not_approver_reason(comment)}): "
            "only an approver can change a root step."
        )
    if latest.get(root.finding_id, comment.id) != comment.id:
        return ledger, (
            f"{written} changed nothing. A later `/root` (comment {latest[root.finding_id]}) "
            "replaced it."
        )
    steps = ", ".join(ROOT_STEPS)
    ids = ", ".join(finding.id for finding in ledger.findings) or "none"
    if root.step not in ROOT_STEPS or root.finding_id not in {f.id for f in ledger.findings}:
        return ledger, (
            f"{written} changed nothing. Write it as `/root <id> <step>`.\n"
            f"Finding ids: {ids}\nSteps: {steps}"
        )
    try:
        before = ledger.get(root.finding_id).root_step
        ledger = ledger.set_root(root.finding_id, root.step, by=BY_APPROVER)
    except LedgerError as error:
        return ledger, f"{written} changed nothing. {error}"
    return ledger, (
        f"{root.finding_id}: root step is now {root.step} (it was {before}), set by "
        f"{comment.author}."
    )
