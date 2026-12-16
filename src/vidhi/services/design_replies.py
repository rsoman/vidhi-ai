"""The one-time reply to an /approve-design that counted for nothing.

Why: an approver who approves too early, or on a spec with no screens, would otherwise think the
design gate is passed. The reply says why nothing happened.
"""

from vidhi.core.commands import APPROVE_DESIGN, is_command
from vidhi.core.context import PrContext
from vidhi.core.design_gate import first_design
from vidhi.core.github import Comment, GitHub
from vidhi.core.markers import read_markers
from vidhi.core.owner import is_approver_comment
from vidhi.core.screens import screens_check


def reply_to_empty_approvals(
    context: PrContext[GitHub], *, pr: int, comments: list[Comment]
) -> None:
    """Answer each approver's /approve-design that counted for nothing, once.

    How:
    1. take the approvers' own /approve-design comments that have no trusted reply yet (the same
       harness-command marker the other commands use); others' are left alone, as they never count;
    2. with none, stop, so a PR without them costs no extra GitHub calls;
    3. on a PR without screens, the reply says there is nothing to design; a label someone else
       changed is left to the gate's refusal, which explains it;
    4. otherwise an approval older than the first finished design had nothing to approve. A later
       one is the gate's business (covered, or replaced by a revised design).
    """
    project = context.project.id
    answered = {
        int(marker.fields["comment"])
        for comment in comments
        if comment.author in context.trusted
        for marker in read_markers(comment.body, kind="command", project=project)
    }
    waiting = [
        c
        for c in comments
        if c.id not in answered
        and is_command(c.body, APPROVE_DESIGN.word)
        and is_approver_comment(c, context.approvers)
    ]
    if not waiting:
        return
    screens = screens_check(
        context.github.pull_request(pr).labels, context.github.label_events(pr), context.approvers
    )
    if screens.overridden:
        return
    first = first_design(comments, project=project, trusted=context.trusted)
    for comment in waiting:
        if not screens.changes_screens:
            why = "this PR does not change screens, so there is no design to approve"
        elif first is None or comment.id < first:
            why = "no design had been posted when it was written"
        else:
            continue
        context.github.create_comment(
            pr,
            f"`{APPROVE_DESIGN.word}` from {comment.author} counts for nothing: {why}.\n"
            f"<!-- harness-command v1 project={project} comment={comment.id} -->",
        )
