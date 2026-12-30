"""Steps for the totals line of a ticket. GitHub is an in-memory stand-in."""

from dataclasses import dataclass, field
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from tests.totals_fake import (
    HEADING,
    Hub,
    context_for,
    refusal,
    run_record,
    status_comments,
    totals_of,
    visible_status,
)
from vidhi.core.context import PrContext
from vidhi.core.outcome import Outcome
from vidhi.core.project import Project, load_project
from vidhi.core.status_comment import stopped_text, waiting_text
from vidhi.core.team_message import WORKING
from vidhi.services.page_status import run_page_status
from vidhi.services.status_comment import show
from vidhi.services.ticket_totals import post_run_record

scenarios("ticket_totals.feature")

RUN = "{seconds:d} seconds, {turns:d} turns and a cost of {cost:g}"
NOT_UPDATED = (
    "The totals were not updated: {why}. Nothing to do now: the next run that ends on this "
    "ticket counts every run again."
)


@dataclass
class World:
    """One scenario's project, GitHub and what the runs said."""

    project: Project
    hub: Hub = field(default_factory=Hub)
    log: Outcome = field(default_factory=Outcome)

    @property
    def context(self) -> PrContext[Hub]:
        """The context of a run."""
        return context_for(self.project, self.hub)

    def end(self, number: int, record: str) -> None:
        """A run ends: its record is posted."""
        post_run_record(self.context, number, record, self.log)

    def said(self) -> str:
        """Everything the runs said."""
        return "\n".join(line.text for line in self.log.lines)


@pytest.fixture
def world(example_repo: Path) -> World:
    """A fresh project and GitHub."""
    return World(load_project(example_repo))


# Given


@given(parsers.parse("PR {pr:d} closes issue {issue:d}"))
def closes_one(world: World, pr: int, issue: int) -> None:
    """A PR that closes one issue."""
    world.hub.pulls[pr] = (issue,)


@given(parsers.parse("PR {pr:d} closes issue {issue:d} and was closed without merging"))
def closed_unmerged(world: World, pr: int, issue: int) -> None:
    """A PR given up."""
    world.hub.pulls[pr] = (issue,)
    world.hub.closed_pulls.add(pr)


@given(parsers.parse("PR {pr:d} closes issue {issue:d} and is merged"))
def closed_merged(world: World, pr: int, issue: int) -> None:
    """A finished PR."""
    world.hub.pulls[pr] = (issue,)
    world.hub.merged_pulls.add(pr)


@given(parsers.parse("PR {pr:d} closes issues {first:d} and {second:d}"))
def closes_two(world: World, pr: int, first: int, second: int) -> None:
    """A PR that closes two issues."""
    world.hub.pulls[pr] = (first, second)


@given(parsers.parse("PR {pr:d} closes issues {first:d}, {second:d} and {third:d}"))
def closes_three(world: World, pr: int, first: int, second: int, third: int) -> None:
    """A PR that names three numbers."""
    world.hub.pulls[pr] = (first, second, third)


@given(parsers.parse("PR {pr:d} closes no issue"))
def closes_none(world: World, pr: int) -> None:
    """A PR on its own."""
    world.hub.pulls[pr] = ()


@given(parsers.parse("there is no number {number:d}"))
def missing(world: World, number: int) -> None:
    """GitHub does not have this number."""
    world.hub.missing.add(number)


@given(parsers.parse("issue {number:d} has {count:d} earlier run of " + RUN))
@given(parsers.parse("issue {number:d} has {count:d} earlier runs of " + RUN))
@given(parsers.parse("PR {number:d} has {count:d} earlier run of " + RUN))
@given(parsers.parse("PR {number:d} has {count:d} earlier runs of " + RUN))
def earlier(world: World, number: int, count: int, seconds: int, turns: int, cost: float) -> None:
    """Records posted before this feature."""
    record = run_record(world.project, seconds=seconds, turns=turns, cost=cost)
    for _ in range(count):
        world.hub.put(number, record)


@given(
    parsers.parse(
        "issue {number:d} has the record of a terminal interview of {seconds:d} seconds that "
        "costs {cost:g}"
    )
)
def interview(world: World, number: int, seconds: int, cost: float) -> None:
    """An interview's record, which counts no turns."""
    record = run_record(world.project, step="issue", seconds=seconds, turns=None, cost=cost)
    world.hub.put(number, record)


@given(parsers.parse("PR {number:d} has a failed run, a stopped run and a repeated review"))
def other_runs(world: World, number: int) -> None:
    """Runs that did not end well, and a second round."""
    for record in (
        run_record(world.project, outcome="error"),
        run_record(world.project, outcome="stuck"),
        run_record(world.project, step="review", round_number=2),
    ):
        world.hub.put(number, record)


@given(
    parsers.parse("a record is quoted in a comment on {number:d} and copied by an outside account")
)
def copies(world: World, number: int) -> None:
    """Text that looks like a run and is none."""
    record = run_record(world.project)
    world.hub.put(number, f"Look at this:\n\n{record}")
    world.hub.put(number, record, author="mallory")


@given(parsers.parse("issue {number:d} takes no writes"))
def no_writes(world: World, number: int) -> None:
    """A token that may only read this issue."""
    world.hub.unwritable.add(number)


@given(parsers.parse("issue {number:d} has a run with all its figures"))
def all_figures(world: World, number: int) -> None:
    """A full record."""
    world.hub.put(number, run_record(world.project))


@given(parsers.parse("issue {number:d} has a run whose time is not known"))
def no_time(world: World, number: int) -> None:
    """A record with no time field."""
    record = run_record(world.project, seconds=0).replace(" duration_s=0", "")
    world.hub.put(number, record)


@given(parsers.parse("issue {number:d} has a run whose turns are not known"))
def no_turns(world: World, number: int) -> None:
    """A record with no turns."""
    world.hub.put(number, run_record(world.project, turns=None, cost=0.0))


# When


@when(parsers.parse("GitHub refuses the reading of the comments of {number:d}"))
@given(parsers.parse("GitHub refuses the reading of the comments of {number:d}"))
def refuse_reading(world: World, number: int) -> None:
    """One place cannot be read."""
    world.hub.unreadable.add(number)


@when(parsers.parse("a run of " + RUN + " ends on {number:d}"))
def a_run_ends(world: World, seconds: int, turns: int, cost: float, number: int) -> None:
    """One run ends."""
    world.end(number, run_record(world.project, seconds=seconds, turns=turns, cost=cost))


@when(parsers.parse('a run that ended "{outcome}" ends on {number:d}'))
def ended_as(world: World, outcome: str, number: int) -> None:
    """A run with this result."""
    world.end(number, run_record(world.project, outcome=outcome))


@when(parsers.parse('the "{step}" step\'s run ends on {number:d}'))
def step_ends(world: World, step: str, number: int) -> None:
    """A run of this step ends."""
    world.end(number, run_record(world.project, step=step))


@when(parsers.parse("a run whose turns and cost are not known ends on {number:d}"))
def unknown_usage(world: World, number: int) -> None:
    """A record with unknown usage."""
    world.end(number, run_record(world.project, counted=False))


@when(parsers.parse("a run whose cost is not known ends on {number:d}"))
def unknown_cost(world: World, number: int) -> None:
    """A record with turns and no cost."""
    world.end(number, run_record(world.project).replace(" est_usd=0.1000", ""))


@when(parsers.parse("the record of the same interview on {number:d}, naming {holder:d}, is posted"))
def pointing_record(world: World, number: int, holder: int) -> None:
    """The record of an issue that does not hold the cost."""
    record = run_record(
        world.project, step="issue", seconds=42, turns=None, cost=0.0, usage_on=holder
    )
    world.end(number, record)


@when(parsers.parse("issue {number:d} takes writes again"))
def writes_again(world: World, number: int) -> None:
    """A later run may write there."""
    world.hub.unwritable.discard(number)


@when(parsers.parse('the status of {issue:d} and {pr:d} changes to "{status}"'))
def status_changes(world: World, issue: int, pr: int, status: str) -> None:
    """The pipeline changes the status text."""
    url = "https://github.com/acme/example/issues/3"
    text = waiting_text(url) if status == "Your turn." else stopped_text()
    show(world.context, issue, pr, text, world.log)


@when(parsers.parse("PR {number:d} is merged"))
def merged(world: World, number: int) -> None:
    """The PR is finished."""
    world.hub.merged_pulls.add(number)


@when(parsers.parse("the harness marks product page rows as built on PR {number:d}"))
def marks_rows(world: World, number: int) -> None:
    """A step that uses no Claude."""
    run_page_status(world.context, number, world.log, round_number=1)


# Then


@then(parsers.parse('{number:d} shows "{line}"'))
def shows(world: World, number: int, line: str) -> None:
    """The one totals line of a place."""
    assert totals_of(world.hub, number) == [line]


@then(parsers.parse("{number:d} has no totals line"))
def shows_none(world: World, number: int) -> None:
    """No totals line there."""
    assert totals_of(world.hub, number) == []


@then(parsers.parse("the status comment on {number:d} holds nothing else to see"))
def nothing_else(world: World, number: int) -> None:
    """The heading and the totals, with no line per step."""
    [line] = totals_of(world.hub, number)
    assert visible_status(world.hub, number) == [WORKING, HEADING, line]


@then(parsers.parse('the status comment on {number:d} says "{words}"'))
def says(world: World, number: int, words: str) -> None:
    """The status text is there too."""
    [body] = status_comments(world.hub, number)
    assert words in body


@then("the log says the status comment could not be written")
def not_written(world: World) -> None:
    """A refused write is noted."""
    assert "The status comment could not be written" in world.said()


@then("the run's result is unchanged")
def same_result(world: World) -> None:
    """The failed update did not mark the run as failed."""
    assert world.log.code == 0


@then(parsers.parse("the log says the totals were not updated because GitHub refused {number:d}"))
def not_updated(world: World, number: int) -> None:
    """The exact message, with GitHub's reason."""
    assert NOT_UPDATED.format(why=refusal(number)) in world.said()
