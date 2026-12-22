"""Whether the latest finished run of a step has an approver's approval.

The design gate and the plan gate work the same way, so the rule lives here once. It reads the run
records harness-step posts, so an agent cannot fake a finished run, and comment ids say what came
after what without comparing clocks.
"""

from dataclasses import dataclass

from vidhi.core.commands import OwnerCommand, is_command
from vidhi.core.github import Comment
from vidhi.core.owner import is_approver_comment, not_approver_reason
from vidhi.core.run_record import read_run_records


@dataclass(frozen=True)
class Approval:
    """Where one PR stands at an approval gate.

    version is the run record comment of the latest run that finished, or None when there is none.
    approval is the approver's command that covers it, or None. ignored holds one sentence for each
    command since the latest run that did not count.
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
) -> Approval:
    """The latest finished run of a step and its approval, from the PR's comments, oldest first.

    runs are that step's runs, from step_runs.

    An approval must come after the latest run of any outcome, because a run that stopped part way
    may already have changed what the owner is asked to approve.
    """
    finished = [comment for comment, outcome in runs if outcome == "ok"]
    if not finished:
        return Approval(None)
    last_run = max(comment.id for comment, _ in runs)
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
    """Each run record comment of the step with its outcome, oldest first.

    Only whole comments from trusted accounts count, so a record quoted by an agent or posted by
    anyone else is not one.
    """
    return [
        (comment, record.fields.get("outcome"))
        for comment in comments
        for record in read_run_records([comment], project=project, trusted=trusted)
        if record.fields.get("step") == step
    ]
