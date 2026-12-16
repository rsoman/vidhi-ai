"""Whether the latest design of a spec PR is approved (the design gate).

Why from the run records: a design version is the record harness-step posts after a design run, so
it is written by the harness, not by an agent, and comment ids say what came after what without
comparing clocks.
"""

from dataclasses import dataclass

from vidhi.core.commands import APPROVE_DESIGN, is_command
from vidhi.core.github import Comment
from vidhi.core.markers import read_markers
from vidhi.core.owner import is_approver_comment, not_approver_reason
from vidhi.core.run_record import read_run_records


@dataclass(frozen=True)
class DesignState:
    """Where one PR stands at the design gate.

    version is the run record comment of the latest design that finished, or None when there is
    none. approval is the approver's /approve-design that covers it, or None. ignored holds one
    sentence for each /approve-design since the latest design run that did not count.
    """

    version: Comment | None
    approval: Comment | None = None
    ignored: tuple[str, ...] = ()


def design_state(
    comments: list[Comment],
    *,
    project: str,
    trusted: frozenset[str],
    approvers: frozenset[str],
) -> DesignState:
    """The design version and its approval, from the PR's comments, oldest first.

    How:
    1. take the design run records: whole comments from trusted accounts, so a record quoted by an
       agent or posted by anyone else is not one;
    2. the version is the latest run that ended ok. With none, there is nothing to approve;
    3. an approval must come after the latest design run of any outcome. A run that stopped part
       way may already have changed the screens, so it closes the gate too;
    4. of the /approve-design comments after that run, one an approver wrote themselves approves;
       the others are listed with why they did not count.
    """
    runs = _design_runs(comments, project=project, trusted=trusted)
    finished = [comment for comment, outcome in runs if outcome == "ok"]
    if not finished:
        return DesignState(None)
    last_run = max(comment.id for comment, _ in runs)
    later = [c for c in comments if c.id > last_run and is_command(c.body, APPROVE_DESIGN.word)]
    approvals = [c for c in later if is_approver_comment(c, approvers)]
    ignored = tuple(
        f"ignored {APPROVE_DESIGN.word} from {c.author}: {not_approver_reason(c)}"
        for c in later
        if c not in approvals
    )
    return DesignState(finished[-1], approvals[-1] if approvals else None, ignored)


def first_design(comments: list[Comment], *, project: str, trusted: frozenset[str]) -> int | None:
    """The comment id of the first design run that ended ok, or None when there is none.

    Why: an approval older than it was given when there was nothing to approve.
    """
    runs = _design_runs(comments, project=project, trusted=trusted)
    return next((comment.id for comment, outcome in runs if outcome == "ok"), None)


def screens_comment(
    comments: list[Comment], version: Comment, *, project: str, trusted: frozenset[str]
) -> Comment:
    """The designer's screens comment for this design version, or the version's run record.

    Why: the run record shows no screens, so a reader wants the designer's own comment. The
    designer marks it, and it belongs to this version when it was posted after the previous design
    run and before this one. An unmarked design still gets a link, to its run record.
    """
    runs = _design_runs(comments, project=project, trusted=trusted)
    previous = max((c.id for c, _ in runs if c.id < version.id), default=0)
    marked = [
        c
        for c in comments
        if previous < c.id < version.id
        and c.author in trusted
        and read_markers(c.body, kind="design", project=project)
    ]
    return marked[-1] if marked else version


def pin_text(*, repository: str, pr: int, project: str, design: Comment, approval: Comment) -> str:
    """The pin comment: links to the approved screens and to the approval, and a marker."""
    base = f"https://github.com/{repository}/pull/{pr}#issuecomment-"
    return (
        f"Design approved: {base}{design.id}, approved in {base}{approval.id}.\n"
        f"<!-- harness-design-pin v1 project={project} design={design.id} "
        f"approval={approval.id} -->"
    )


def _design_runs(
    comments: list[Comment], *, project: str, trusted: frozenset[str]
) -> list[tuple[Comment, object]]:
    """Each design run record comment of this project with its outcome, oldest first.

    Only whole comments from trusted accounts count (vidhi.core.run_record), so a record quoted by
    an agent or posted by anyone else is not one.
    """
    return [
        (comment, record.fields.get("outcome"))
        for comment in comments
        for record in read_run_records([comment], project=project, trusted=trusted)
        if record.fields.get("step") == "design"
    ]
