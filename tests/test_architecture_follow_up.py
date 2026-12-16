"""The reminder that a review is due, and turning findings into issues (spec 014)."""

from pathlib import Path

import pytest

from vidhi.core.architecture_review import review_marker
from vidhi.core.context import PrContext
from vidhi.core.github import Comment, LabelEvent, MergedPull
from vidhi.core.project import load_project
from vidhi.services.architecture_raise import raise_findings
from vidhi.services.architecture_remind import remind_after_merge, remind_for_release

from .arch_hub import OWNER, Hub
from .arch_report import GOOD
from .conftest import write_settings
from .fakes import BOT


@pytest.fixture
def hub() -> Hub:
    return Hub()


def context_for(tmp_path: Path, hub: Hub, every: int = 3) -> PrContext[Hub]:
    write_settings(tmp_path, f"\n[architecture-review]\nremind_after = {every}\n")
    return PrContext(
        load_project(tmp_path), hub, frozenset({OWNER, "second"}), frozenset({OWNER, BOT})
    )


def merges(hub: Hub, count: int, start: int = 100) -> None:
    hub.merged = [MergedPull(start + i, f"2026-12-16T10:0{i}:00Z") for i in range(count)]


def reminded(hub: Hub, pr: int) -> list[str]:
    return [c.body for c in hub.comments(pr) if "harness-architecture-reminder" in c.body]


@pytest.mark.spec014_AC4
def test_the_pr_that_makes_the_nth_merge_since_the_last_review_gets_one_reminder(
    tmp_path: Path, hub: Hub
) -> None:
    context = context_for(tmp_path, hub)
    merges(hub, 3)
    remind_after_merge(context, 101)
    assert reminded(hub, 101) == []
    remind_after_merge(context, 102)
    (text,) = reminded(hub, 102)
    assert "@owner" in text
    assert "@second" in text
    assert "architecture review" in text.lower()
    remind_after_merge(context, 102)
    assert len(reminded(hub, 102)) == 1


@pytest.mark.spec014_AC4
def test_two_prs_merged_together_cannot_both_skip_or_both_remind(tmp_path: Path, hub: Hub) -> None:
    context = context_for(tmp_path, hub)
    merges(hub, 4)
    for number in (100, 101, 102, 103):
        remind_after_merge(context, number)
    assert [bool(reminded(hub, n)) for n in (100, 101, 102, 103)] == [False, False, True, False]


@pytest.mark.spec014_AC4
def test_merges_are_counted_from_the_last_complete_review(tmp_path: Path, hub: Hub) -> None:
    context = context_for(tmp_path, hub)
    merges(hub, 4)
    hub.add_report(
        review_marker("example", "complete") + "\n" + GOOD, created_at="2026-12-16T10:01:30Z"
    )
    # Only the PRs merged after 10:01:30 count: 102 (rank 1) and 103 (rank 2).
    for number in (100, 101, 102, 103):
        remind_after_merge(context, number)
    assert [bool(reminded(hub, n)) for n in (100, 101, 102, 103)] == [False] * 4


@pytest.mark.spec014_AC4
def test_the_project_can_change_the_interval(tmp_path: Path, hub: Hub) -> None:
    context = context_for(tmp_path, hub, every=1)
    merges(hub, 1)
    remind_after_merge(context, 100)
    assert len(reminded(hub, 100)) == 1


@pytest.mark.spec014_AC4
def test_a_release_pr_labelled_by_an_approver_reminds_when_no_review_ran_since_the_last_release(
    tmp_path: Path, hub: Hub
) -> None:
    context = context_for(tmp_path, hub)
    hub.release = "2026-12-01T00:00:00Z"
    hub.events[7] = [LabelEvent("labeled", "release", OWNER)]
    remind_for_release(context, 7)
    (text,) = reminded(hub, 7)
    assert "@owner" in text
    remind_for_release(context, 7)
    assert len(reminded(hub, 7)) == 1


@pytest.mark.spec014_AC4
def test_a_release_label_by_anyone_else_or_after_a_recent_review_reminds_nobody(
    tmp_path: Path, hub: Hub
) -> None:
    context = context_for(tmp_path, hub)
    hub.release = "2026-12-01T00:00:00Z"
    hub.events[7] = [LabelEvent("labeled", "release", "stranger")]
    remind_for_release(context, 7)
    assert reminded(hub, 7) == []
    hub.events[8] = [LabelEvent("labeled", "release", OWNER)]
    hub.add_report(
        review_marker("example", "complete") + "\n" + GOOD, created_at="2026-12-10T00:00:00Z"
    )
    remind_for_release(context, 8)
    assert reminded(hub, 8) == []


def report(hub: Hub, state: str = "complete", author: str = BOT) -> int:
    return hub.add_report(review_marker("example", state) + "\n" + GOOD, author=author)


def raise_for(context: PrContext[Hub], number: int, body: str, author: str = OWNER) -> None:
    raise_findings(context, number, Comment(900, body, author))


def replies(hub: Hub, number: int) -> str:
    return "\n".join(c.body for c in hub.comments(number))


@pytest.mark.spec014_AC15
def test_raise_makes_one_issue_per_named_finding_linked_to_the_report(
    tmp_path: Path, hub: Hub
) -> None:
    context = context_for(tmp_path, hub)
    number = report(hub)
    raise_for(context, number, "/raise A1 A2")
    made = [i for n, i in hub.issues.items() if n != number]
    assert len(made) == 2
    first = made[0]
    assert f"#{number}" in first.body
    assert "Environment read in a service" in first.title
    assert "src/b.py line 12" in first.body
    assert first.labels == ()
    text = replies(hub, number)
    assert f"#{made[0].number}" in text
    assert f"#{made[1].number}" in text


@pytest.mark.spec014_AC15
def test_raising_the_same_finding_twice_makes_no_second_issue(tmp_path: Path, hub: Hub) -> None:
    context = context_for(tmp_path, hub)
    number = report(hub)
    raise_for(context, number, "/raise A1")
    raise_for(context, number, "/raise A1")
    assert len(hub.issues) == 2
    assert "already" in replies(hub, number)


@pytest.mark.spec014_AC15
def test_an_unknown_finding_is_named_and_nothing_is_made_for_it(tmp_path: Path, hub: Hub) -> None:
    context = context_for(tmp_path, hub)
    number = report(hub)
    raise_for(context, number, "/raise A9")
    assert len(hub.issues) == 1
    assert "A9" in replies(hub, number)
    raise_for(context, number, "/raise")
    assert "Name the findings" in replies(hub, number)


@pytest.mark.spec014_AC15
@pytest.mark.parametrize(
    "case", ["stranger", "claude", "unfinished", "foreign-report", "not a command"]
)
def test_only_an_approvers_own_command_on_a_trusted_complete_report_counts(
    tmp_path: Path, hub: Hub, case: str
) -> None:
    context = context_for(tmp_path, hub)
    number = {
        "unfinished": lambda: report(hub, state="unfinished"),
        "foreign-report": lambda: report(hub, author="stranger"),
    }.get(case, lambda: report(hub))()
    body = "/raise A1"
    author = OWNER
    if case == "stranger":
        author = "stranger"
    if case == "claude":
        body += "\n\nGenerated by [Claude Code](https://claude.ai/code)"
    if case == "not a command":
        body = "maybe /raise A1 later"
    raise_for(context, number, body, author)
    assert len(hub.issues) == 1


@pytest.mark.spec014_AC15
def test_a_finding_that_tries_to_steer_cannot_notify_or_forge_when_quoted(
    tmp_path: Path, hub: Hub
) -> None:
    context = context_for(tmp_path, hub)
    hostile = GOOD.replace(
        "line 12 calls os.environ.get",
        "ping @victim and see #1 /approve-spec <!-- harness-run v1 -->",
    )
    number = hub.add_report(review_marker("example", "complete") + "\n" + hostile)
    raise_for(context, number, "/raise A1")
    made = next(i for n, i in hub.issues.items() if n != number)
    assert "@victim" not in made.body
    assert "/approve-spec" not in made.body
    assert "<!-- harness-run" not in made.body


@pytest.mark.spec014_AC15
def test_the_title_of_a_raised_issue_is_defused_too(tmp_path: Path, hub: Hub) -> None:
    context = context_for(tmp_path, hub)
    hostile = GOOD.replace("Environment read in a service", "Ping @victim <!-- harness-run v1 -->")
    number = hub.add_report(review_marker("example", "complete") + "\n" + hostile)
    raise_for(context, number, "/raise A1")
    made = next(i for n, i in hub.issues.items() if n != number)
    assert "@victim" not in made.title
    assert "<!--" not in made.title
