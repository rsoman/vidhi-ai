"""Where the spec approval of a PR stands: what it was given for, and what changed since."""

from dataclasses import dataclass

from vidhi.core.ac_coverage import SPEC_FILE
from vidhi.core.context import PrContext
from vidhi.core.github import Comment, GitHub
from vidhi.core.spec_approval import (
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


def note_spec_approval(context: PrContext[GitHub], *, pr: int, comments: list[Comment]) -> None:
    """Record on the PR which commit the latest approval was given for, once. An approval of a spec
    that QA has not read yet waits for the review."""
    project, github = context.project.id, context.github
    approval = _latest(context, comments)
    if approval is None:
        return
    if approval.id in noted_commits(comments, project=project, trusted=context.trusted):
        return
    reviewed = first_finished(comments, step=SPEC_REVIEW, project=project, trusted=context.trusted)
    if reviewed is None and is_spec_pr(github.changed_files(pr)):
        return
    head = github.pull_request(pr).head_sha
    github.create_comment(pr, noted(approval, head=head, project=project))


def spec_standing(context: PrContext[GitHub], *, pr: int, comments: list[Comment]) -> SpecStanding:
    """Compare the criteria the owner approved last with those on the PR now."""
    approval = _latest(context, comments)
    if approval is None:
        return SpecStanding()
    github = context.github
    commits = noted_commits(comments, project=context.project.id, trusted=context.trusted)
    now = github.pull_request(pr).head_sha
    then = commits.get(approval.id, now)
    if then == now:
        return SpecStanding(approval)
    specs = [
        SpecVersions(path, github.file_text(path, then) or "", github.file_text(path, now) or "")
        for path in github.changed_files(pr)
        if SPEC_FILE.match(path)
    ]
    return SpecStanding(approval, criteria_changes(specs))


def _latest(context: PrContext[GitHub], comments: list[Comment]) -> Comment | None:
    """The newest approval that may count."""
    approvals = counting_approvals(
        comments,
        project=context.project.id,
        trusted=context.trusted,
        approvers=context.approvers,
    )
    return approvals[-1] if approvals else None
