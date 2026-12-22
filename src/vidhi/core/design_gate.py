"""Whether the latest design of a spec PR is approved (the design gate).

Why from the run records: a design version is the record harness-step posts after a design run, so
it is written by the harness, not by an agent, and comment ids say what came after what without
comparing clocks.
"""

from vidhi.core.commands import APPROVE_DESIGN
from vidhi.core.github import Comment
from vidhi.core.markers import read_markers
from vidhi.core.step_approval import Approval, approval_state, first_finished, step_runs


def design_state(
    comments: list[Comment],
    *,
    project: str,
    trusted: frozenset[str],
    approvers: frozenset[str],
) -> Approval:
    """The latest design that finished and its approval, from the PR's comments, oldest first."""
    return approval_state(
        comments,
        runs=step_runs(comments, step="design", project=project, trusted=trusted),
        command=APPROVE_DESIGN,
        approvers=approvers,
    )


def first_design(comments: list[Comment], *, project: str, trusted: frozenset[str]) -> int | None:
    """The comment id of the first design run that ended ok, or None when there is none.

    Why: an approval older than it was given when there was nothing to approve.
    """
    return first_finished(comments, step="design", project=project, trusted=trusted)


def screens_comment(
    comments: list[Comment], version: Comment, *, project: str, trusted: frozenset[str]
) -> Comment:
    """The designer's screens comment for this design version, or the version's run record.

    Why: the run record shows no screens, so a reader wants the designer's own comment. The
    designer marks it, and it belongs to this version when it was posted after the previous design
    run and before this one. An unmarked design still gets a link, to its run record.
    """
    runs = step_runs(comments, step="design", project=project, trusted=trusted)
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
