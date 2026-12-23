"""Steps for features/rule_command.feature (spec 006: /uphold and /dismiss by comment).

Registered in test_run_records_feature.py, like block_steps.py, because the scenarios also use
that module's PR, "commented", "owner runs harness-step" and "Claude ran" steps, and
block_steps.py's "owner commands are applied" and reply steps. The harness functions are looked
up when a step runs, so a missing one fails each scenario on its own instead of the whole module.
"""

from pytest_bdd import given, parsers, then, when

from tests.bdd.block_steps import REPLY, TRUSTED
from tests.fakes import FakeGitHub
from vidhi.core.github import Comment
from vidhi.core.ledger import Finding, Ledger, save_ledger
from vidhi.core.project import Project
from vidhi.services import export, metrics
from vidhi.services import owner_commands as ledgercli

# The approvers unless a scenario names others, as in block_steps.py.
APPROVERS = frozenset({"the-owner"})


def _finding(finding_id: str, *, status: str, history: tuple[str, ...]) -> Finding:
    """A blocking, high-confidence review finding with this id, status and history."""
    return Finding(
        id=finding_id,
        step="review",
        round=1,
        blocking=True,
        confidence="high",
        rule="AC2",
        file="src/app.py",
        line_start=3,
        line_end=4,
        evidence="example evidence",
        status=status,  # type: ignore[arg-type]
        reply="the engineer's answer",
        history=history,
    )


@given(
    parsers.parse(
        'the ledger has disputed "{first}", disputed "{second}", accepted "{accepted}" and '
        'dismissed "{dismissed}"'
    )
)
def ledger_with_disputes(
    github: FakeGitHub, first: str, second: str, accepted: str, dismissed: str
) -> None:
    """Save a ledger with two open disputes, an accepted finding and one already dismissed."""
    ledger = Ledger(
        (
            _finding(first, status="disputed", history=("open",)),
            _finding(second, status="disputed", history=("open",)),
            _finding(accepted, status="accepted", history=("open",)),
            _finding(dismissed, status="dismissed", history=("open", "disputed")),
        )
    )
    save_ledger(github, pr=7, ledger=ledger, project="example")


@given(parsers.parse('PR {pr:d} is labelled "{label}"'))
def given_labelled(github: FakeGitHub, label: str) -> None:
    """The PR carries this label already (the engineer's triage added ai:disputed)."""
    github.labels.append(label)


@given(parsers.parse("PR {pr:d} is a draft"))
def is_draft(github: FakeGitHub) -> None:
    """The PR is still a draft."""
    github.draft = True


@given("the ledger comment is broken")
def broken_ledger(github: FakeGitHub) -> None:
    """Someone edited the ledger comment by hand and broke its JSON."""
    for comment in github.stored:
        if Ledger.from_comment(comment.body, project="example") is not None:
            broken = comment.body.replace('"status"', '"status', 1)
            github.update_comment(comment.id, broken)
            return
    raise AssertionError("no ledger comment")


@given("GitHub refuses to save the ledger")
def refuses_save(github: FakeGitHub) -> None:
    """Every later comment edit fails, as when GitHub refuses or cannot be reached."""
    github.refuse_updates = True


def _approvers(state: dict[str, object]) -> frozenset[str]:
    """The scenario's approvers, the owner alone unless a step named others."""
    approvers = state.get("approvers", APPROVERS)
    assert isinstance(approvers, frozenset)
    return approvers  # pyright: ignore[reportUnknownVariableType]


@when(parsers.parse('"{author}" commented "{text}"'))
def comments_later(github: FakeGitHub, author: str, text: str) -> None:
    """A comment posted between two runs of the harness."""
    github.post_as(author, text)


@when(parsers.parse('the owner edits that comment to "{text}"'))
def edits_comment(github: FakeGitHub, text: str) -> None:
    """The owner changes their latest comment after the harness answered it."""
    latest = [c for c in github.stored if c.author == "the-owner"][-1]
    github.stored = [
        Comment(id=c.id, body=text, author=c.author) if c.id == latest.id else c
        for c in github.stored
    ]


@given(parsers.parse('the finding "{finding_id}" was fixed'))
def was_fixed(github: FakeGitHub, finding_id: str) -> None:
    """A review saw the finding fixed."""
    for comment in github.stored:
        ledger = Ledger.from_comment(comment.body, project="example")
        if ledger is not None:
            body = ledger.check(finding_id, fixed=True).to_comment("example")
            github.update_comment(comment.id, body)


@when(parsers.parse("the harness is asked to mark PR {pr:d} ready"))
def ask_ready(github: FakeGitHub, state: dict[str, object], pr: int) -> None:
    """`harness-ledger ready <pr>`, as the engineer's implement step runs it."""
    _ready(github, state, pr, label=False)


@when(parsers.parse("the harness is asked to mark PR {pr:d} ready with the ready-to-merge label"))
def ask_ready_label(github: FakeGitHub, state: dict[str, object], pr: int) -> None:
    """`harness-ledger ready <pr> --label`, as the owner's /vidhi:run runs it."""
    _ready(github, state, pr, label=True)


def _ready(github: FakeGitHub, state: dict[str, object], pr: int, *, label: bool) -> None:
    """Run mark_ready and keep its exit code and what it printed to stderr."""
    project = state["project"]
    assert isinstance(project, Project)
    outcome = ledgercli.mark_ready(github, project, pr=pr, label=label)
    state["exit"], state["stderr"] = outcome.code, outcome.stderr


def _saved(github: FakeGitHub) -> Ledger:
    """The ledger as saved on the PR now."""
    for _, body in github.list_comments(7):
        ledger = Ledger.from_comment(body, project="example")
        if ledger is not None:
            return ledger
    raise AssertionError("no ledger comment")


def _replies(github: FakeGitHub) -> list[str]:
    """The bodies of the trusted replies to owner commands."""
    return [
        c.body for c in github.stored if c.author in TRUSTED and REPLY.search(c.body) is not None
    ]


@then(
    parsers.re(
        r'the saved ledger shows "(?P<finding_id>[^"]+)" with status "(?P<status>[^"]+)" '
        r'after "(?P<before>[^"]+)"'
    )
)
def shows_moved(github: FakeGitHub, finding_id: str, status: str, before: str) -> None:
    """The finding has the new status, and the status it left is the last one in its history."""
    finding = _saved(github).get(finding_id)
    assert finding.status == status
    assert finding.history[-1] == before
    assert finding.reply == "the engineer's answer"


@then(
    parsers.re(r'the saved ledger shows "(?P<finding_id>[^"]+)" with status "(?P<status>[^"]+)"$')
)
def shows_unchanged(github: FakeGitHub, finding_id: str, status: str) -> None:
    """The finding still has this status."""
    assert _saved(github).get(finding_id).status == status


@then(parsers.parse('the note of "{finding_id}" in the saved ledger says "{text}"'))
def note_says(github: FakeGitHub, finding_id: str, text: str) -> None:
    """The finding's note holds the ruling, with the owner's reason when there was one."""
    assert _saved(github).get(finding_id).note == text


@then(parsers.parse("PR {pr:d} has {count:d} replies to the command"))
def replies_count(github: FakeGitHub, count: int) -> None:
    """Exactly this many trusted replies were posted."""
    assert len(_replies(github)) == count, _replies(github)


@then(parsers.parse('one reply mentions "{text}"'))
def one_reply_mentions(github: FakeGitHub, text: str) -> None:
    """At least one trusted reply holds this text."""
    assert any(text in reply for reply in _replies(github)), _replies(github)


@then(parsers.parse('PR {pr:d} is not labelled "{label}"'))
def not_labelled(github: FakeGitHub, label: str) -> None:
    """The PR does not carry this label."""
    assert label not in github.labels


@then(parsers.parse("PR {pr:d} is still a draft"))
def still_draft(github: FakeGitHub) -> None:
    """Nothing marked the PR ready."""
    assert github.draft


@then(parsers.parse("PR {pr:d} is no longer a draft"))
def no_longer_draft(github: FakeGitHub) -> None:
    """The harness marked the PR ready for review."""
    assert not github.draft


@then("the command succeeds")
def command_succeeds(state: dict[str, object]) -> None:
    """The command exited 0; what it printed shows if not."""
    assert state["exit"] == 0, state.get("stderr")


@then(
    parsers.parse(
        'the export labels "{first}" as "{first_label}" and "{second}" as "{second_label}"'
    )
)
def export_labels(
    github: FakeGitHub, first: str, first_label: str, second: str, second_label: str
) -> None:
    """The export's judgements carry the owner's rulings, read from the ledger (spec 002 AC45)."""
    ledger = _saved(github)
    comments = tuple(github.stored)
    assert first_label in export.judgements(ledger.get(first), comments, APPROVERS)
    assert second_label in export.judgements(ledger.get(second), comments, APPROVERS)


@then(parsers.parse("the metrics count {upheld:d} dispute upheld and {dismissed:d} dismissed"))
def metrics_count(github: FakeGitHub, upheld: int, dismissed: int) -> None:
    """The metrics count the rulings as disputes upheld and dismissed (spec 002 AC32)."""
    record = metrics.PrRecord(
        number=7,
        title="t",
        state="open",
        labels=(),
        created_at="2026-12-15T09:00:00Z",
        merged_at=None,
        additions=1,
        deletions=0,
        comments=tuple(github.stored),
        commit_dates=(),
        first_commit_checks=(),
        spec_text=None,
    )
    counts = metrics._finding_counts(  # pyright: ignore[reportPrivateUsage]
        record, list(github.stored), project="example", approvers=APPROVERS
    )
    # R4 was dismissed before these rulings, so it counts too.
    assert counts["disputes_upheld"] == str(upheld)
    assert counts["disputes_dismissed"] == str(dismissed + 1)
