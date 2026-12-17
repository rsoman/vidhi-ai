"""Reminding the approvers that an architecture review is due.

Two moments: a PR is merged (every Nth merge since the last review), and a PR that prepares a
release is labelled by an approver. The reminder is one comment on that PR that names the
approvers, because a comment alone notifies nobody who has not watched the PR.
"""

from vidhi.core.architecture_review import (
    REMINDER_KIND,
    release_due,
    reminder_due,
)
from vidhi.core.context import PrContext
from vidhi.core.github import ArchitectureGitHub
from vidhi.core.markers import read_markers
from vidhi.core.outcome import Outcome
from vidhi.services.architecture_review import last_complete_report

# The label an approver puts on a PR that prepares a release.
RELEASE_LABEL = "release"


def remind_after_merge(context: PrContext[ArchitectureGitHub], pr: int) -> Outcome:
    """Comment on the PR when it is the Nth, 2Nth... PR merged since the last complete review.

    Why by position and not by count: two PRs merged at the same moment each see the same total,
    so a count could skip the reminder or post it twice. A PR's position among the merged ones
    (by merge time, then number) is the same whenever the job runs.

    How:
    1. the last complete report's creation time is where counting starts (none: the beginning);
    2. list the PRs merged since, order them, and find this PR's place;
    3. when the place is a multiple of the project's number and this PR has no reminder yet,
       comment.
    """
    outcome = Outcome()
    last = last_complete_report(context)
    merged = context.github.merged_pulls_since(last.created_at if last else "")
    ordered = sorted(merged, key=lambda pull: (pull.merged_at, pull.number))
    rank = next((i + 1 for i, pull in enumerate(ordered) if pull.number == pr), 0)
    if not reminder_due(rank, context.project.architecture_every):
        outcome.say(f"PR {pr} is merge number {rank} since the last review: no reminder.")
        return outcome
    _remind(
        context,
        pr,
        "merged",
        f"{rank} PRs have merged since the last architecture review.",
        outcome,
    )
    return outcome


def remind_for_release(context: PrContext[ArchitectureGitHub], pr: int) -> Outcome:
    """Comment on a PR that prepares a release when no review ran since the previous release.

    Only a release label an approver put on counts: anyone who can triage can add a label, and
    the reminder is a nudge only the owner's own signal should cause.
    """
    outcome = Outcome()
    github = context.github
    by_approver = any(
        event.action == "labeled"
        and event.label == RELEASE_LABEL
        and event.actor in context.approvers
        for event in github.label_events(pr)
    )
    if not by_approver:
        outcome.say(f"No approver put the {RELEASE_LABEL} label on PR {pr}: no reminder.")
        return outcome
    last = last_complete_report(context)
    if not release_due(
        last_review=last.created_at if last else None, last_release=github.latest_release_time()
    ):
        outcome.say("A review ran since the previous release: no reminder.")
        return outcome
    _remind(
        context,
        pr,
        "release",
        "No architecture review has run since the previous release.",
        outcome,
    )
    return outcome


def _remind(
    context: PrContext[ArchitectureGitHub], pr: int, why: str, reason: str, outcome: Outcome
) -> None:
    """Post the reminder once per PR and reason: a PR that already has one gets no second."""
    project = context.project
    for comment in context.github.comments(pr):
        found = read_markers(comment.body, kind=REMINDER_KIND, project=project.id)
        if comment.author in context.trusted and any(m.fields["why"] == why for m in found):
            outcome.say(f"PR {pr} already has its reminder.")
            return
    names = " ".join(f"@{login}" for login in sorted(context.approvers))
    marker = f"<!-- harness-{REMINDER_KIND} v1 project={project.id} why={why} -->"
    context.github.create_comment(
        pr,
        f"{names} An architecture review is due. {reason} "
        "Start one from the Actions tab (vidhi architecture review, Run workflow). "
        f"It only advises; nothing is blocked.\n{marker}",
    )
    outcome.say(f"Reminder posted on PR {pr}.")
