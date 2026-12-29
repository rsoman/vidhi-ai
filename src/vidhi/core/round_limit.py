"""Which round limits the owner's latest /fix still allows one more run past."""

from vidhi.core.commands import FIX, is_command
from vidhi.core.github import Comment
from vidhi.core.owner import is_approver_comment
from vidhi.core.run_record import read_run_records

# The steps that stop at a limit on rounds.
LIMITED_STEPS = ("spec-review", "plan-challenge", "review-tests", "bug-check", "review", "fix")


def latest_fix(comments: list[Comment], approvers: frozenset[str]) -> int:
    """The id of the latest /fix an approver wrote, 0 when there is none."""
    ids = [
        comment.id
        for comment in comments
        if is_command(comment.body, FIX.word) and is_approver_comment(comment, approvers)
    ]
    return max(ids, default=0)


# Exempt from the argument limit: each is a separate fact about the PR or who counts on it.
def fix_unused(  # noqa: PLR0913
    comments: list[Comment],
    *,
    step: str,
    project: str,
    trusted: frozenset[str],
    approvers: frozenset[str],
    returned: frozenset[int] = frozenset(),
) -> bool:
    """Whether no run of this step has used the latest /fix. A run uses it when it started after
    it; only a fix round also uses it when it does not finish. returned names the comments of
    rounds that were given back."""
    latest = latest_fix(comments, approvers)
    if not latest:
        return False
    for comment in comments:
        if comment.id in returned:
            continue
        for record in read_run_records([comment], project=project, trusted=trusted):
            fields = record.fields
            if fields["step"] != step or (step != "fix" and fields["outcome"] != "ok"):
                continue
            named = fields.get("fix")
            # An older record names nothing, so one written after the /fix counts as using it.
            if named == latest or (named is None and comment.id > latest):
                return False
    return True
