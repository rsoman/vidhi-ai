"""Where the spec approval of a PR stands: what it was given for, and what changed since."""

from dataclasses import dataclass

from vidhi.core.ac_coverage import SPEC_FILE
from vidhi.core.context import PrContext
from vidhi.core.github import Comment, GitHub
from vidhi.core.spec_approval import (
    Noted,
    SpecVersions,
    counting_approvals,
    criteria_changes,
    noted,
    noted_commits,
)
from vidhi.core.spec_pr import SPEC_REVIEW, is_spec_pr
from vidhi.core.step_approval import first_finished


@dataclass(frozen=True)
class SpecStanding:
    """The latest approval that may count, and the criteria that changed after it, "" for none."""

    approval: Comment | None = None
    changes: str = ""

    @property
    def approved(self) -> bool:
        """Whether the criteria are approved as they are now."""
        return self.approval is not None and not self.changes


def note_spec_approval(
    context: PrContext[GitHub], *, pr: int, comments: list[Comment], head: str = ""
) -> None:
    """Record on the PR which commit the latest approval was given for, once: the given commit, or
    the PR's latest. An approval of a spec that QA has not read yet waits for the review."""
    project, github = context.project.id, context.github
    approval = _latest(context, comments)
    if approval is None:
        return
    if approval.id in noted_commits(comments, project=project, trusted=context.trusted):
        return
    reviewed = first_finished(comments, step=SPEC_REVIEW, project=project, trusted=context.trusted)
    files = github.changed_files(pr)
    if reviewed is None and is_spec_pr(files):
        return
    what = Noted(head or github.pull_request(pr).head_sha, _specs(files))
    github.create_comment(pr, noted(approval, what, project=project))


def note_late_approval(
    context: PrContext[GitHub], *, pr: int, before: list[Comment], head: str
) -> None:
    """Note an approval that arrived while a step ran, with the commit the step started from, so
    that what the step pushed is not taken as approved."""
    if not head:
        return
    last = max((comment.id for comment in before), default=0)
    comments = context.github.comments(pr)
    approval = _latest(context, comments)
    if approval and approval.id > last:
        note_spec_approval(context, pr=pr, comments=comments, head=head)


def spec_standing(context: PrContext[GitHub], *, pr: int, comments: list[Comment]) -> SpecStanding:
    """Compare the criteria the owner approved last with those on the PR now."""
    approval = _latest(context, comments)
    if approval is None:
        return SpecStanding()
    github = context.github
    commits = noted_commits(comments, project=context.project.id, trusted=context.trusted)
    now = github.pull_request(pr).head_sha
    then = commits.get(approval.id)
    if then is None or then.head == now:
        return SpecStanding(approval)
    # A spec that left the PR since then is still compared, so a change cannot be undone unseen.
    paths = sorted({*then.specs, *_specs(github.changed_files(pr))})
    specs = [
        SpecVersions(
            path, github.file_text(path, then.head) or "", github.file_text(path, now) or ""
        )
        for path in paths
        if SPEC_FILE.match(path)
    ]
    return SpecStanding(approval, criteria_changes(specs))


def _specs(files: list[str]) -> tuple[str, ...]:
    """The spec files among these paths."""
    return tuple(path for path in files if SPEC_FILE.match(path))


def _latest(context: PrContext[GitHub], comments: list[Comment]) -> Comment | None:
    """The newest approval that may count."""
    approvals = counting_approvals(
        comments,
        project=context.project.id,
        trusted=context.trusted,
        approvers=context.approvers,
    )
    return approvals[-1] if approvals else None
