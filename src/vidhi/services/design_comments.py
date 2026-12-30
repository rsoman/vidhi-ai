"""The replies and records harness-step posts on a PR about the design approval."""

from vidhi.core.commands import APPROVE_DESIGN, OwnerCommand, is_command
from vidhi.core.context import PrContext
from vidhi.core.design_gate import design_state, first_design, pin_text, screens_comment
from vidhi.core.github import Comment, GitHub
from vidhi.core.markers import read_markers
from vidhi.core.owner import is_approver_comment
from vidhi.core.screens import screens_check
from vidhi.core.team_message import your_turn
from vidhi.services.team_post import post_team


def reply_to_empty_approvals(
    context: PrContext[GitHub], *, pr: int, comments: list[Comment]
) -> None:
    """Answer, once, each /approve-design that did not count, so the approver knows why."""
    project = context.project.id
    waiting = unanswered_approvals(context, comments=comments, command=APPROVE_DESIGN)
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
        post_team(
            context.github,
            pr,
            your_turn(
                f"`{APPROVE_DESIGN.word}` from {comment.author} counts for nothing: {why}.\n"
                f"<!-- harness-command v1 project={project} comment={comment.id} -->"
            ),
        )


def unanswered_approvals(
    context: PrContext[GitHub], *, comments: list[Comment], command: OwnerCommand
) -> list[Comment]:
    """The approvers' own comments with this command that the harness has not answered yet."""
    answered = {
        int(marker.fields["comment"])
        for comment in comments
        if comment.author in context.trusted
        for marker in read_markers(comment.body, kind="command", project=context.project.id)
    }
    return [
        c
        for c in comments
        if c.id not in answered
        and is_command(c.body, command.word)
        and is_approver_comment(c, context.approvers)
    ]


def pin_approved_design(context: PrContext[GitHub], *, pr: int, comments: list[Comment]) -> None:
    """Post which design was approved, once for each approved version."""
    project = context.project.id
    screens = screens_check(
        context.github.pull_request(pr).labels, context.github.label_events(pr), context.approvers
    )
    if not screens.changes_screens:
        return
    state = design_state(
        comments, project=project, trusted=context.trusted, approvers=context.approvers
    )
    if state.version is None or state.approval is None:
        return
    design = screens_comment(comments, state.version, project=project, trusted=context.trusted)
    pinned = {
        (marker.fields["design"], marker.fields["approval"])
        for comment in comments
        if comment.author in context.trusted
        for marker in read_markers(comment.body, kind="design-pin", project=project)
    }
    if (design.id, state.approval.id) in pinned:
        return
    context.github.create_comment(
        pr,
        pin_text(
            repository=context.project.repository,
            pr=pr,
            project=project,
            design=design,
            approval=state.approval,
        ),
    )
