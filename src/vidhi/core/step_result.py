"""What each step must leave on GitHub, and how to say that it is missing."""

import re
from dataclasses import dataclass

from vidhi.core.document_parts import walkthrough_problems
from vidhi.core.ledger import CLOSED, Ledger
from vidhi.core.markers import MARKER, Marker, read_markers
from vidhi.core.spec_pr import SPEC_REVIEW
from vidhi.core.steps import PLAN_CHALLENGE

# Steps that end with an open PR, or with a comment on the issue when there is none yet.
ISSUE_RESULT_STEPS = {"spec", "bug-repro"}
# Each review step with the kind of the hidden line that ends its comment.
REVIEW_KINDS = {
    "spec-review": "spec-review",
    "review-tests": "test-review",
    "bug-check": "bug-check",
    "review": "review",
    "qa": "qa",
}
RESULT_STEPS = ISSUE_RESULT_STEPS | {"plan", "walkthrough"} | REVIEW_KINDS.keys()
# Comments the harness writes itself, which say nothing about the team's work.
HARNESS_KINDS = {
    "ledger",
    "run",
    "command",
    "pipeline",
    "design-pin",
    "plan-pin",
    "plan-problem",
    "gap",
    "reopen",
    "plan-incomplete",
    "spec-pin",
    "test-dispute",
    "fix-said",
    "status",
}
# How a walkthrough with a part missing is refused.
WALKTHROUGH_REFUSED = "The walkthrough does not count:"
TRY_AGAIN = "Comment `/walkthrough` to try again."
# How the harness's own message starts when a review goes in circles.
LOOP_STOPPED = "Loop stopped:"


@dataclass(frozen=True)
class Left:
    """What one run left: its comments, the findings before and after it, the PR's latest commit
    and, for a step on an issue, whether an open PR closes it."""

    comments: tuple[str, ...]
    before: Ledger
    after: Ledger
    head: str = ""
    has_pr: bool = False


def what_is_missing(step: str, number: int, left: Left, *, project: str) -> str:
    """The sentence that says why the step is not finished, or "" when its result is there."""
    start = f"The {step} step did not finish"
    if step in ISSUE_RESULT_STEPS:
        found = left.has_pr or any(map(_is_teams_comment, left.comments))
        return "" if found else f"{start}: no PR closes issue {number}."
    if step == "plan":
        found = any(map(_is_teams_comment, left.comments))
        return "" if found else f"{start}: it posted no comment on the PR."
    if step == "walkthrough":
        latest = _walkthroughs_of_head(left, project)
        if not latest:
            return f"{start}: it posted no walkthrough of the latest commit."
        problems = walkthrough_problems(latest[-1])
        return f"{WALKTHROUGH_REFUSED} {'; '.join(problems)}. {TRY_AGAIN}" if problems else ""
    reviews = _lines(left, REVIEW_KINDS[step], project)
    if not reviews:
        return f"{start}: it posted no review comment."
    wrong = _unsaid(step, left) or _wrong_count(step, reviews[-1], left)
    return f"{start}. {wrong}" if wrong else ""


def _walkthroughs_of_head(left: Left, project: str) -> list[str]:
    """The run's walkthroughs that are about the PR's latest commit."""
    return [
        text
        for text in left.comments
        if any(
            line.fields["head"] == left.head
            for line in read_markers(text, kind="walkthrough", project=project)
        )
    ]


def without_added(before: Ledger, after: Ledger) -> Ledger:
    """The findings without those the run added. Changes to older findings stay."""
    known = {finding.id for finding in before.findings}
    return Ledger(tuple(f for f in after.findings if f.id in known))


def _is_teams_comment(text: str) -> bool:
    """Whether the comment has text a reader can see and is not one of the harness's own."""
    if any(match.group(1) in HARNESS_KINDS for match in MARKER.finditer(text)):
        return False
    return bool(re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL).strip())


def _lines(left: Left, kind: str, project: str) -> list[Marker]:
    """The hidden lines of this kind in the run's comments."""
    return [m for text in left.comments for m in read_markers(text, kind=kind, project=project)]


def _unsaid(step: str, left: Left) -> str:
    """Which earlier findings the round did not call fixed or not fixed, or ""."""
    if step == SPEC_REVIEW:
        return ""
    now = {finding.id: finding for finding in left.after.findings}
    silent = [
        f.id
        for f in left.before.findings
        if f.status not in CLOSED
        and not f.asks_owner
        and f.step not in (PLAN_CHALLENGE, SPEC_REVIEW)
        and f.id in now
        and now[f.id].checks == f.checks
        and now[f.id].status not in CLOSED
    ]
    if not silent or any(text.startswith(LOOP_STOPPED) for text in left.comments):
        return ""
    return f"It did not say whether these are fixed: {', '.join(silent)}."


def _wrong_count(step: str, review: Marker, left: Left) -> str:
    """What does not add up between the review's comment and the findings list, or "". A review
    may also count older findings that are still open."""
    # A finding the harness refused because it was fixed before is in the comment, not in the list.
    if any(text.startswith(LOOP_STOPPED) for text in left.comments):
        return ""
    named = int(review.fields["blocking"]) + int(review.fields["nonblocking"])
    known = {finding.id for finding in left.before.findings}
    added = len([f for f in left.after.findings if f.id not in known])
    older = [f for f in left.before.findings if f.step == step and f.status not in CLOSED]
    if added <= named <= added + len(older):
        return ""
    word = "finding" if named == 1 else "findings"
    return f"The review names {named} {word}, but the findings list got {added}."


# What the harness writes, after what is missing, when a run pushed its work and did not finish.
WORK_ON = "Its work is on the branch `{branch}`."
# A branch name that cannot be read as an option of a command.
NAMED_BRANCH = re.compile(WORK_ON.format(branch=r"([A-Za-z0-9][\w./-]*)").replace(".", r"\.", 1))


def earlier_branch(notes: list[str], step: str, issue: int) -> str:
    """The branch an earlier run of this issue left, or "". notes are comments of trusted
    accounts, oldest first. The team can write such a note too, so only a name the step itself
    makes is believed: a bug's set name, or a spec's."""
    if step == "bug-repro":
        return f"bug-{issue}"
    named = [branch for note in notes for branch in NAMED_BRANCH.findall(note)]
    ours = [branch for branch in named if branch.startswith("spec-")]
    return ours[-1] if ours else ""
