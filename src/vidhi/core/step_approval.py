"""Whether an approver approved a step's latest finished run. Used for designs and plans."""

from dataclasses import dataclass

from vidhi.core.commands import OwnerCommand, is_command
from vidhi.core.github import Comment
from vidhi.core.owner import is_approver_comment, not_approver_reason
from vidhi.core.run_record import read_run_records


@dataclass(frozen=True)
class Approval:
    """Where a PR stands: the latest finished run, its approval, and the approvals that did not
    count.
    """

    version: Comment | None
    approval: Comment | None = None
    ignored: tuple[str, ...] = ()


def approval_state(
    comments: list[Comment],
    *,
    runs: list[tuple[Comment, object]],
    command: OwnerCommand,
    approvers: frozenset[str],
    after: int = 0,
) -> Approval:
    """The latest finished run of a step and its approval. The approval must come after every run of
    that step, and after the comment with the id `after`.
    """
    finished = [comment for comment, outcome in runs if outcome == "ok"]
    if not finished:
        return Approval(None)
    last_run = max(after, *(comment.id for comment, _ in runs))
    later = [c for c in comments if c.id > last_run and is_command(c.body, command.word)]
    approvals = [c for c in later if is_approver_comment(c, approvers)]
    ignored = tuple(
        f"ignored {command.word} from {c.author}: {not_approver_reason(c)}"
        for c in later
        if c not in approvals
    )
    return Approval(finished[-1], approvals[-1] if approvals else None, ignored)


def first_finished(
    comments: list[Comment], *, step: str, project: str, trusted: frozenset[str]
) -> int | None:
    """The comment id of the first run of the step that finished, or None when there is none."""
    runs = step_runs(comments, step=step, project=project, trusted=trusted)
    return next((comment.id for comment, outcome in runs if outcome == "ok"), None)


def step_runs(
    comments: list[Comment], *, step: str, project: str, trusted: frozenset[str]
) -> list[tuple[Comment, object]]:
    """The run records of a step with how each ended, oldest first."""
    return [
        (comment, record.fields.get("outcome"))
        for comment in comments
        for record in read_run_records([comment], project=project, trusted=trusted)
        if record.fields.get("step") == step
    ]
