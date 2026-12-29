"""Steps for the rule that decides which issue a PR belongs to. GitHub is an in-memory stand-in
that reads descriptions with the harness's real reader."""

from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from tests.closing_fake import DESCRIPTIONS, Described, metric_source
from tests.conftest import write_settings
from tests.test_pipeline import OWNER, Claude, ready, said, step
from vidhi.core.context import PrContext
from vidhi.core.github import Comment, GitHubError
from vidhi.core.outcome import Outcome
from vidhi.core.pipeline import Trigger
from vidhi.core.project import load_project
from vidhi.core.run_record import Usage, format_record
from vidhi.services.export import pr_export
from vidhi.services.metrics import build_row
from vidhi.services.page_status import run_page_status
from vidhi.services.pipeline import accept
from vidhi.services.pipeline_run import claim
from vidhi.services.run_start import start_run
from vidhi.services.run_step import ClaudeRun, run_step
from vidhi.services.tell_owner import tell_owner
from vidhi.services.ticket_totals import post_run_record

from ..fakes import BOT

scenarios("one_closing_rule.feature")

TOLD = "PR #{pr} is worked on under #{owner}, the lowest issue it closes"
ACTION = "Change the description of PR #{pr} so that it closes only one of them."


@dataclass
class World:
    """One scenario's GitHub, context and the runs of the team."""

    context: PrContext[Described]
    claude: Claude = field(default_factory=Claude)
    before: int = 0
    records: dict[str, Any] = field(default_factory=dict[str, Any])

    @property
    def hub(self) -> Described:
        """The stand-in GitHub."""
        return self.context.github

    def comment(self, number: int, body: str, login: str) -> None:
        """Post a comment and hand it to the pipeline."""
        kind = "next" if body == "/run-next" else "gate"
        comment_id = self.hub.create_comment(number, body, login)
        self.before = comment_id
        trigger = Trigger(
            kind, number, Comment(comment_id, body, login), on_pr=number in self.hub.prs
        )
        accept(self.context, trigger)

    def replies(self, number: int) -> str:
        """What the harness said after the last comment."""
        return "\n".join(c.body for c in self.hub.comments(number) if c.id > self.before)


@pytest.fixture
def world(tmp_path: Path) -> World:
    """A fresh project and GitHub, with issues 7 and 9."""
    write_settings(tmp_path)
    hub = Described()
    hub.add_issue(7)
    hub.add_issue(9)
    context = PrContext(load_project(tmp_path), hub, frozenset({OWNER}), frozenset({OWNER, BOT}))
    return World(context)


# Given


@given(parsers.parse('PR {pr:d} has the description "{description}"'))
def described(world: World, pr: int, description: str) -> None:
    """A PR with this description; " then " starts a new line."""
    world.hub.describe(pr, DESCRIPTIONS.get(description, description.replace(" then ", "\n")))


@given(
    parsers.parse('PR {pr:d} has the description "{description}" and was closed without merging')
)
def described_closed(world: World, pr: int, description: str) -> None:
    """A PR given up."""
    world.hub.describe(pr, description)
    world.hub.prs[pr] = replace(world.hub.prs[pr], state="closed")


@given(parsers.parse("PR {pr:d} is {state}"))
def in_state(world: World, pr: int, state: str) -> None:
    """A PR that is closed, merged or from a fork."""
    changes: dict[str, dict[str, Any]] = {
        "closed": {"state": "closed"},
        "merged": {"state": "closed", "merged": True},
        "from a fork": {"head_repo": "stranger/example"},
    }
    world.hub.prs[pr] = replace(world.hub.prs[pr], **changes[state])


@given("issues 7 and 9 are run by the pipeline")
def both_run(world: World) -> None:
    """Both features carry the pipeline's label."""
    world.hub.add_labels(7, ["ai:pipeline"])
    world.hub.add_labels(9, ["ai:pipeline"])


@given(parsers.parse("issue {number:d} is run by the pipeline"))
def one_run(world: World, number: int) -> None:
    """A feature the pipeline started."""
    world.hub.add_labels(number, ["ai:pipeline"])


@given(parsers.parse("issue {number:d} is a {kind}"))
def of_kind(world: World, number: int, kind: str) -> None:
    """A feature, or a bug with its label."""
    if kind == "bug":
        world.hub.add_labels(number, ["bug"])


@given("issue 9 is running and PR 12 carries the pipeline's label")
def running(world: World) -> None:
    """A feature in the middle of its work."""
    world.hub.add_labels(9, ["ai:pipeline", "ai:running"])
    world.hub.describe(12, "Closes #9")
    world.hub.add_labels(12, ["ai:pipeline"])


@given(parsers.parse('issues 15, 20 and 30 are bugs with page rows "15", "20" and "15 and 30"'))
def bug_rows(world: World) -> None:
    """Three product page rows that are not yet working."""
    for number in (15, 20, 30):
        world.hub.add_issue(number, "bug")
    rows = [
        "| Id | Criterion | Source | Status |",
        "|---|---|---|---|",
        "| X-1 | One. | x | not yet working (#15) |",
        "| X-2 | Two. | x | not yet working (#20) |",
        "| X-3 | Three. | x | not yet working (#15, #30) |",
    ]
    world.hub.contents["docs/product/x.md"] = "\n".join(rows) + "\n"


@given(parsers.parse("issue 7 has {seven:d} questions and issue 9 has {nine:d}"))
def questions(world: World, seven: int, nine: int) -> None:
    """The hidden question counts on each issue."""
    for number, count in ((7, seven), (9, nine)):
        marker = f"<!-- harness-questions v1 project=example step=issue count={count} -->"
        world.hub.create_comment(number, marker)


@given(parsers.parse("issue {number:d} is running"))
def one_running(world: World, number: int) -> None:
    """A feature in the middle of its work."""
    world.hub.add_labels(number, ["ai:pipeline", "ai:running"])


@given(parsers.parse("PR {pr:d} carries the pipeline's label"))
def labelled(world: World, pr: int) -> None:
    """A PR the team is working on."""
    world.hub.add_labels(pr, ["ai:pipeline"])


@given(parsers.parse("the interview of issue 7 cost {seven:d} and that of issue 9 cost {nine:d}"))
def interviews(world: World, seven: int, nine: int) -> None:
    """A run record of each issue's interview."""
    for number, cost in ((7, seven), (9, nine)):
        record = format_record(
            world.context.project,
            role="po",
            step="issue",
            round_number=1,
            harness="h",
            head="none",
            usage=Usage(1, 1, 1, 1, 0, 0, cost),
            outcome="ok",
        )
        world.hub.create_comment(number, record)


# When


@when(parsers.parse('an approver comments "{body}" on PR {pr:d}'))
def approver_comments(world: World, body: str, pr: int) -> None:
    """The approver's own comment."""
    world.comment(pr, body, OWNER)


@when(parsers.parse('a stranger comments "{body}" on PR {pr:d}'))
def stranger_comments(world: World, body: str, pr: int) -> None:
    """A comment from someone who does not approve."""
    world.comment(pr, body, "stranger")


@when(parsers.parse("a run ends on PR {pr:d}"))
def run_ends(world: World, pr: int) -> None:
    """A run record is posted."""
    record = format_record(
        world.context.project,
        role="engineer",
        step="implement",
        round_number=1,
        harness="h",
        head="h1",
        usage=Usage(1, 1, 1, 1, 0, 0, 0.1),
        outcome="ok",
    )
    post_run_record(world.context, pr, record, Outcome())


@when(parsers.parse("the owner labels ready issue {number:d}"))
def labels_ready(world: World, number: int) -> None:
    """The issue is queued and the next job takes it."""
    accept(world.context, ready(number))
    step(world.context, world.claude, [])


@when(parsers.parse("the owner comments run-next on issue {number:d}"))
def comments_next(world: World, number: int) -> None:
    """The owner asks the pipeline to carry on."""
    world.hub.add_labels(number, ["ai:pipeline"])
    world.comment(number, "/run-next", OWNER)


@when(parsers.parse("the owner runs the {name} step for issue {number:d} on their computer"))
def runs_locally(world: World, name: str, number: int) -> None:
    """The step by hand, and the message after it."""
    outcome = run_step(name, number, world.context, ClaudeRun(world.claude))
    tell_owner(world.context, name, number, outcome)


@when("the pipeline is switched off")
def switched_off(world: World) -> None:
    """The next job finds the pipeline off."""
    claim(world.context, 0, hops=0, dispatch=lambda number, hops: None, enabled=False)


@when(parsers.parse("the page rows of PR {pr:d} are marked"))
def rows_marked(world: World, pr: int) -> None:
    """The harness's own step."""
    run_page_status(world.context, pr, Outcome(), round_number=1)


@when(parsers.parse("the weekly metrics read PR {pr:d}"))
def metrics_read(world: World, pr: int) -> None:
    """One row of the weekly file, read from GitHub."""
    record = metric_source(world.hub, pr).metric_prs()[0]
    world.records = build_row(
        record,
        project="example",
        approvers=world.context.approvers,
        trusted=world.context.trusted,
        escaped={},
    )


@when(parsers.parse("GitHub refuses to start the next run of issue {number:d}"))
def refused(world: World, number: int) -> None:
    """The start of the next run fails."""

    def send(inputs: dict[str, str]) -> None:
        raise GitHubError("GitHub answered 500", status=500)

    start_run(world.context, number, 1, send)


# Then


@then("issue 7 is queued and issue 9 is not")
def seven_queued(world: World) -> None:
    """Only the lowest issue carries on."""
    assert "ai:queued" in world.hub.labels(7)
    assert "ai:queued" not in world.hub.labels(9)


@then(parsers.parse("the status comment of issue {number:d} counts 1 run"))
def counted(world: World, number: int) -> None:
    """The totals line of the ticket."""
    assert any("1 run," in c.body for c in world.hub.comments(number))


@then(parsers.parse("issue {number:d} has no status comment"))
@then(parsers.parse("PR {number:d} has no status comment"))
def no_status(world: World, number: int) -> None:
    """Nothing was written about the other ticket."""
    assert not any("harness-status" in c.body for c in world.hub.comments(number))


@then("the weekly metrics and the export read the description as issue 7")
def read_as_seven(world: World) -> None:
    """Both take the issue from the same record."""
    assert metric_source(world.hub, 12).metric_prs()[0].issue_number == 7


@then(parsers.parse("PR {pr:d} belongs to no issue"))
def belongs_nowhere(world: World, pr: int) -> None:
    """No closing line counts."""
    assert world.hub.issue_closed_by(pr) is None


@then(parsers.parse("PR {pr:d} belongs to issue {number:d}"))
def belongs(world: World, pr: int, number: int) -> None:
    """The lowest real issue."""
    assert world.hub.issue_closed_by(pr) == number


@then(parsers.parse("no PR closes issue {number:d}"))
def none_closes(world: World, number: int) -> None:
    """The other direction agrees."""
    assert world.hub.pulls_closing(number) == []


@then(
    parsers.parse(
        "issue {number:d} is told that PR {pr:d} is worked on under issue {owner:d}, "
        'to carry on with "{command}"'
    )
)
def told(world: World, number: int, pr: int, owner: int, command: str) -> None:
    """The exact message: what to change, how to carry on and why."""
    last = (
        f"Run `{command}` in Claude Code to carry on."
        if command.startswith("/vidhi")
        else f"Comment `{command}` to carry on."
    )
    why = f"{TOLD.format(pr=pr, owner=owner)}, so nothing is started for #{number}."
    expected = f"What you do now\n\n1. {ACTION.format(pr=pr)}\n2. {last}\n\nWhy: {why}"
    assert expected in said(world.hub, number)


@then("the team did not run")
def no_run(world: World) -> None:
    """No Claude call was made."""
    assert world.claude.calls == []


@then(parsers.parse("the team starts the spec of issue {number:d}"))
def spec_starts(world: World, number: int) -> None:
    """The shared PR was not in the way."""
    assert world.claude.calls == [f"/vidhi:spec {number}"]


@then(parsers.parse("PR {pr:d} is told that it is worked on under issue {owner:d}"))
def pr_told(world: World, pr: int, owner: int) -> None:
    """The reply on the PR."""
    assert TOLD.format(pr=pr, owner=owner) in world.replies(pr)


@then(parsers.parse("issue {number:d} is not queued"))
def not_queued(world: World, number: int) -> None:
    """Nothing was started."""
    assert "ai:queued" not in world.hub.labels(number)


@then(parsers.parse("PR {pr:d} has no reply"))
def no_reply(world: World, pr: int) -> None:
    """A stranger's comment is left alone."""
    assert world.replies(pr) == ""


@then(parsers.parse("PR {pr:d} no longer carries the pipeline's label"))
def label_gone(world: World, pr: int) -> None:
    """The automatic review covers it again."""
    assert "ai:pipeline" not in world.hub.labels(pr)


@then(parsers.parse('the rows of "{first}" and "{second}" are built'))
def rows_built(world: World, first: str, second: str) -> None:
    """Both rows changed."""
    page = world.hub.contents["docs/product/x.md"]
    assert page.count("| built |") == 2
    assert "| X-1 | One. | x | built |" in page and "| X-2 | Two. | x | built |" in page


@then(parsers.parse('the row of "{row}" is not, and PR {pr:d} is told about issue {issue:d}'))
def row_waits(world: World, row: str, pr: int, issue: int) -> None:
    """The third row waits for its other bug."""
    assert "not yet working (#15, #30)" in world.hub.contents["docs/product/x.md"]
    assert f"#{issue}" in said(world.hub, pr)


@then(parsers.parse("its row shows {count:d} issue questions"))
def row_counts(world: World, count: int) -> None:
    """The other issue's questions are not added."""
    assert world.records["questions_issue"] == str(count)


@then(parsers.parse("PR {pr:d} still carries the pipeline's label"))
def label_kept(world: World, pr: int) -> None:
    """The other issue's work is left alone."""
    assert "ai:pipeline" in world.hub.labels(pr)


@then("its row and its export lines hold only the figures of issue 7")
def only_seven(world: World) -> None:
    """Interview cost in the row, and the question lines of the export."""
    assert float(world.records["est_usd_total"]) == 1
    pr = metric_source(world.hub, 12).metric_prs()[0]
    lines, _ = pr_export(
        pr,
        project="example",
        approvers=world.context.approvers,
        trusted=world.context.trusted,
        outcome=Outcome(),
    )
    asked = [(line["issue"], line["count"]) for line in lines if line["kind"] == "questions"]
    assert asked == [(7, 2)]
