"""The owner is told what to do next (spec 053): the message at every stop."""

import ast
import json
import re
import sys
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path

import pytest

from tests.conftest import write_settings
from tests.fakes import BOT
from tests.test_pipeline import OWNER, Claude, Hub, ready, said, step
from tests.test_pipeline_moves import APPROVED, BUILT, CHECKED, FROZEN, finding, run
from vidhi.core.context import PrContext
from vidhi.core.github import GitHubError, PullRequest
from vidhi.core.ledger import Finding, Ledger, LedgerError
from vidhi.core.next_step import Stop, for_computer, for_pipeline
from vidhi.core.outcome import Outcome
from vidhi.core.pipeline import Move, PrState, Trigger, explain_first, next_move
from vidhi.core.project import load_project
from vidhi.services import pipeline_plan
from vidhi.services.issue_prs import IssuePrs
from vidhi.services.owner_commands import add_findings, apply_owner_commands, load_ledger
from vidhi.services.pipeline import accept
from vidhi.services.pipeline_run import MAX_HOPS, abort, claim
from vidhi.services.tell_owner import tell_owner

Cause = Callable[[Hub, PrContext[Hub]], None]
HEADING = "What you do now"
ISSUE, PR = 1, 2
SPEC = PrState(spec_approved=False, head="h2", spec_pr=True)
STOP_MODULES = (
    "core/next_step.py",
    "core/pipeline.py",
    "core/pipeline_stops.py",
    "services/issue_prs.py",
    "services/pipeline.py",
    "services/pipeline_plan.py",
    "services/pipeline_run.py",
    "services/tell_owner.py",
)
SOURCE = Path(__file__).resolve().parents[1] / "src" / "vidhi"


def spec_finding(finding_id: str, status: str = "accepted", blocking: bool = True) -> Finding:
    """One finding of QA's spec review, with what it still needs."""
    history = () if status == "open" else ("open",)
    base = replace(finding(finding_id, status, blocking), step="spec-review", history=history)
    return replace(base, evidence="AC2 has no failure case.", reply="The owner edits the title.")


def plan_finding(status: str) -> Finding:
    """One finding of the plan challenge."""
    return replace(finding("R1", status), id="P1", step="plan-challenge", rule="promise 1")


REVIEWED = replace(SPEC, records=[run("spec-review")])
TRIED_ONCE = replace(
    SPEC, records=[run("spec-review"), run("spec-answer")], findings=(spec_finding("S2"),)
)
TRIED_TWICE = replace(TRIED_ONCE, records=[*TRIED_ONCE.records, run("spec-answer")])
OPEN_TEST = (replace(finding("T1", "open"), step="review-tests"),)
CAP = [run("fix"), run("fix")]

# Every stop that is chosen from what is on a PR: a state, and whether the owner restarted.
STATES: dict[str, PrState] = {
    "spec review rounds spent": replace(SPEC, records=[run("spec-review", "h1")] * 3),
    "open at the finish": replace(
        CHECKED,
        records=[*CHECKED.records, run("page-status")],
        findings=(plan_finding("accepted"),),
    ),
    "test dispute": replace(CHECKED, disputed_tests=("test_adds: Expect 3.",)),
    "spec finding tried once": TRIED_ONCE,
    "spec finding tried twice": TRIED_TWICE,
    "spec finding disputed": replace(REVIEWED, findings=(spec_finding("S1", "disputed"),)),
    "spec to approve": REVIEWED,
    "design missing": replace(APPROVED, screens=True),
    "design to approve": replace(APPROVED, screens=True, design_posted=True),
    "finding disputed": replace(CHECKED, findings=(finding("R1", "disputed"),)),
    "fix rounds spent": replace(
        CHECKED, records=[*CHECKED.records, *CAP], findings=(finding("R1", "accepted"),)
    ),
    "fix changed nothing": replace(
        CHECKED, records=[*CHECKED.records, run("fix")], findings=(finding("R1", "accepted"),)
    ),
    "open after triage": replace(
        BUILT, records=[run("review-tests"), run("triage")], findings=OPEN_TEST
    ),
    "tests pushed nothing": replace(APPROVED, records=[run("tests")]),
    "plan rounds spent": replace(
        APPROVED,
        plan_approved=False,
        plan_to_answer=("P1",),
        records=[run("plan-challenge")] * 3,
        findings=(plan_finding("open"),),
    ),
    "plan finding not closed": replace(
        APPROVED,
        plan_approved=False,
        plan_challenged=True,
        plan_unclosed=("P1",),
        findings=(plan_finding("accepted"),),
    ),
    "plan to approve": replace(APPROVED, plan_approved=False, plan_challenged=True),
    "question on a part of the plan": replace(APPROVED, plan_approved=False, part_asking=("P2",)),
    "tests rounds spent": replace(
        APPROVED, records=[run("tests", "h0"), *[run("review-tests", "h1")] * 3]
    ),
    "tests not frozen": replace(APPROVED, records=[run("tests", "h0"), run("review-tests")]),
    "review rounds spent": replace(
        APPROVED, records=[*FROZEN, run("implement", "h1"), *[run("review", "h1")] * 3]
    ),
    "ready to merge": replace(CHECKED, records=[*CHECKED.records, run("page-status")]),
}


@pytest.fixture
def hub() -> Hub:
    """One issue the pipeline works on."""
    hub = Hub()
    hub.add_issue(ISSUE)
    return hub


@pytest.fixture
def context(tmp_path: Path, hub: Hub) -> PrContext[Hub]:
    """The example project on that GitHub."""
    write_settings(tmp_path)
    return PrContext(load_project(tmp_path), hub, frozenset({OWNER}), frozenset({OWNER, BOT}))


def asking(hub: Hub, number: int) -> list[str]:
    """The comments that ask the owner for something."""
    return [c.body for c in hub.comments(number) if c.author == BOT and HEADING in c.body]


def actions(message: str) -> list[str]:
    """The lines of the message that say what to do, without their numbers."""
    block = message.split("\n\n")[2]
    return [re.sub(r"^\d+\. ", "", line) for line in block.splitlines()]


def spec_pr(hub: Hub, *findings: Finding, steps: tuple[str, ...] = ("spec-review",)) -> None:
    """A spec PR on which these steps ran and left these findings."""
    hub.add_pr(PR, ISSUE)
    hub.add_labels(PR, ["owner:ai"])
    hub.files = ["specs/001-x.md"]
    hub.create_comment(PR, Ledger(findings).to_comment("example"))
    for name in steps:
        fields = f"project=example role=qa step={name} round=1 head=h1 outcome=ok"
        hub.create_comment(PR, f"<!-- harness-run v1 {fields} -->")


def comment(context: PrContext[Hub], number: int, body: str, kind: str) -> None:
    """The owner writes a comment and the pipeline hears it."""
    context.github.create_comment(number, body, OWNER)
    last = context.github.comments(number)[-1]
    accept(context, Trigger(kind, number, last, on_pr=number in context.github.prs))


# The stops of a run, each caused once -------------------------------------------------------------


class Asks(Claude):
    """A stand-in for Claude that puts a label on the issue, as the team does to ask the owner."""

    def __init__(self, hub: Hub, label: str, number: int = ISSUE) -> None:
        """Keep the GitHub, the label and the issue or PR it goes on."""
        super().__init__(text="Which limit do you want?")
        self.hub, self.label, self.number = hub, label, number

    def __call__(self, command: list[str], env: dict[str, str]) -> str:
        """Ask, then end well."""
        self.hub.create_comment(self.number, "1. Which limit do you want?")
        self.hub.add_labels(self.number, [self.label])
        return super().__call__(command, env)


def team_asks(hub: Hub, context: PrContext[Hub]) -> None:
    """The team has questions."""
    accept(context, ready())
    step(context, Asks(hub, "ai:needs-human"), [])


def goes_in_circles(hub: Hub, context: PrContext[Hub]) -> None:
    """The same finding came back after it was fixed."""
    hub.queued(ISSUE)
    spec_pr(hub, spec_finding("S1", "open"))
    step(context, Asks(hub, "ai:stuck", PR), [])


def step_fails(hub: Hub, context: PrContext[Hub]) -> None:
    """Claude did not finish."""
    accept(context, ready())
    step(context, Claude(subtype="error_max_turns"), [])


def claude_refuses(hub: Hub, context: PrContext[Hub]) -> None:
    """The limit of the subscription is reached."""
    accept(context, ready())
    step(context, Claude(subtype="error_during_execution", text="usage limit reached"), [])


def run_dies(hub: Hub, context: PrContext[Hub]) -> None:
    """The workflow run was cancelled."""
    hub.queued(ISSUE)
    hub.add_labels(ISSUE, ["ai:running"])
    abort(context, ISSUE, dispatch=lambda f, h: None)


def switched_off(hub: Hub, context: PrContext[Hub]) -> None:
    """The owner switched the pipeline off between two steps."""
    hub.queued(ISSUE)
    hub.add_labels(ISSUE, ["ai:running"])
    claim(context, ISSUE, hops=0, dispatch=lambda f, h: None, enabled=False)


def too_many_runs(hub: Hub, context: PrContext[Hub]) -> None:
    """The safety limit on runs in a row."""
    hub.queued(ISSUE)
    claim(context, 0, hops=MAX_HOPS, dispatch=lambda f, h: None)


def unreadable(hub: Hub, context: PrContext[Hub]) -> None:
    """Someone broke the findings list."""
    hub.queued(ISSUE)
    hub.add_pr(PR, ISSUE)
    hub.create_comment(PR, "<!-- harness-ledger v1 project=example -->\n```json\nbroken\n```")
    with pytest.raises(LedgerError):
        claim(context, 0, hops=0, dispatch=lambda f, h: None)


def carried_on_too_early(hub: Hub, context: PrContext[Hub]) -> None:
    """The owner carries on while the findings list is still broken."""
    hub.add_labels(ISSUE, ["ai:pipeline"])
    hub.add_pr(PR, ISSUE)
    hub.create_comment(PR, "<!-- harness-ledger v1 project=example -->\n```json\nbroken\n```")
    comment(context, PR, "/run-next", "next")


def github_fails(hub: Hub, context: PrContext[Hub]) -> None:
    """GitHub does not answer when the feature is read."""

    class Down(Hub):
        """GitHub that cannot list pull requests."""

        def pulls_closing(self, issue: int) -> list[PullRequest]:
            """Fail as GitHub does when it is down."""
            raise GitHubError("GitHub answered 502")

    hub.queued(ISSUE)
    down = Down(hub.issues, said=hub.said)
    with pytest.raises(GitHubError):
        claim(replace(context, github=down), 0, hops=0, dispatch=lambda f, h: None)


def changes_settings(hub: Hub, context: PrContext[Hub]) -> None:
    """The PR changes what a run may do."""
    hub.queued(ISSUE)
    hub.add_pr(PR, ISSUE)
    hub.files = [".claude/settings.json"]
    step(context, Claude(), [])


def pr_closed(hub: Hub, context: PrContext[Hub]) -> None:
    """The owner closed the PR."""
    hub.queued(ISSUE)
    hub.add_pr(PR, ISSUE)
    hub.prs[PR] = PullRequest(PR, "h1", (), state="closed")
    step(context, Claude(), [])


def _ran_on_issue(hub: Hub, name: str) -> None:
    """A step ran on the issue and ended well."""
    fields = f"project=example role=qa step={name} round=1 outcome=ok"
    hub.create_comment(ISSUE, f"<!-- harness-run v1 {fields} -->")


def _continue(hub: Hub, context: PrContext[Hub]) -> None:
    """The next run of a feature that is already running."""
    hub.add_labels(ISSUE, ["ai:pipeline", "ai:running"])
    step(context, Claude(), [], feature=ISSUE)


def spec_left_no_pr(hub: Hub, context: PrContext[Hub]) -> None:
    """The spec step ran and there is no PR."""
    _ran_on_issue(hub, "spec")
    _continue(hub, context)


def no_test_pr(hub: Hub, context: PrContext[Hub]) -> None:
    """The reproduction of a bug ran and there is no PR."""
    hub.add_labels(ISSUE, ["bug"])
    _ran_on_issue(hub, "bug")
    _ran_on_issue(hub, "bug-repro")
    _continue(hub, context)


def no_criterion(hub: Hub, context: PrContext[Hub]) -> None:
    """Nothing says what is right for this bug."""
    hub.add_labels(ISSUE, ["bug", "ai:needs-spec"])
    _ran_on_issue(hub, "bug")
    _continue(hub, context)


def accepted_risk(hub: Hub, context: PrContext[Hub]) -> None:
    """The bug was accepted as a risk earlier."""
    hub.add_labels(ISSUE, ["bug"])
    hub.create_comment(ISSUE, "Accepted.\n<!-- harness-accepted-risk v1 project=example -->")
    _ran_on_issue(hub, "bug")
    _continue(hub, context)


# On the issue as long as there is no open PR, else on the PR.
RUNS: dict[Cause, int] = {
    team_asks: ISSUE,
    goes_in_circles: PR,
    step_fails: ISSUE,
    claude_refuses: ISSUE,
    run_dies: ISSUE,
    switched_off: ISSUE,
    too_many_runs: ISSUE,
    unreadable: PR,
    carried_on_too_early: PR,
    github_fails: ISSUE,
    changes_settings: PR,
    pr_closed: ISSUE,
    spec_left_no_pr: ISSUE,
    no_test_pr: ISSUE,
    no_criterion: ISSUE,
    accepted_risk: ISSUE,
}


@pytest.mark.spec053_AC1
@pytest.mark.parametrize("cause", RUNS, ids=lambda cause: cause.__name__)
def test_each_stop_of_a_run_asks_once_and_says_what_to_do(
    hub: Hub, context: PrContext[Hub], cause: Cause
) -> None:
    cause(hub, context)
    asked = [*asking(hub, ISSUE), *asking(hub, PR)]
    assert len(asked) == 1
    assert asked[0].startswith(f"Your turn.\n\n{HEADING}\n\n")
    assert asking(hub, RUNS[cause]) == asked
    others = [c.body for n in (ISSUE, PR) for c in hub.comments(n) if c.author == BOT]
    others = [body for body in others if body not in asked]
    assert not [body for body in others if "/run-next" in body or "/fix" in body]


@pytest.mark.spec053_AC1
@pytest.mark.parametrize("name", STATES)
def test_each_stop_of_a_pr_says_what_to_do(name: str) -> None:
    move = next_move(STATES[name])
    assert move.step is None
    assert move.message.startswith(f"Your turn.\n\n{HEADING}\n\n")
    assert all(line.endswith(".") for line in actions(move.message))


@pytest.mark.spec053_AC1
@pytest.mark.parametrize("cause", [run_dies, switched_off, too_many_runs])
def test_with_an_open_pr_the_message_is_on_the_pr(
    hub: Hub, context: PrContext[Hub], cause: Cause
) -> None:
    spec_pr(hub)
    cause(hub, context)
    assert len(asking(hub, PR)) == 1
    assert asking(hub, ISSUE) == []


@pytest.mark.spec053_AC1
def test_a_stop_always_has_something_to_do() -> None:
    with pytest.raises(ValueError, match="what the owner does"):
        Stop((), "Why.", then="nothing")
    with pytest.raises(ValueError, match="step or a stop"):
        Move(None)


def _stop_lines() -> set[tuple[str, int]]:
    """Where the code makes a stop: the file and the first line of each call."""
    found: set[tuple[str, int]] = set()
    for name in STOP_MODULES:
        tree = ast.parse((SOURCE / name).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            called = node.func if isinstance(node, ast.Call) else None
            if isinstance(called, ast.Name) and called.id in ("Stop", "_stuck"):
                found.add((name, called.lineno))
    return found


@pytest.fixture
def stops_made(monkeypatch: pytest.MonkeyPatch) -> Iterator[set[tuple[str, int]]]:
    """Notes each line of the code that made a stop."""
    made: set[tuple[str, int]] = set()

    checked = Stop.__post_init__

    def noted(stop: Stop) -> None:
        """Check the stop as always, and remember every line that led to it."""
        frame = sys._getframe(1)
        while frame:
            path = Path(frame.f_code.co_filename)
            if path.is_relative_to(SOURCE):
                made.add((path.relative_to(SOURCE).as_posix(), frame.f_lineno))
            frame = frame.f_back
        checked(stop)

    monkeypatch.setattr(Stop, "__post_init__", noted)
    yield made


@pytest.mark.spec053_AC1
def test_no_stop_in_the_code_is_left_out_here(
    tmp_path: Path, stops_made: set[tuple[str, int]]
) -> None:
    write_settings(tmp_path)
    project = load_project(tmp_path)
    for cause in (*RUNS, pr_not_ready, sign_in_lost, by_hand_fails, by_hand_unreadable):
        hub = Hub()
        hub.add_issue(ISSUE)
        people = (frozenset({OWNER}), frozenset({OWNER, BOT}))
        cause(hub, PrContext(project, hub, *people))
    for state in STATES.values():
        next_move(state)
    shared = PullRequest(3, head_sha="h", labels=())
    IssuePrs(2, shared=((shared, 1),)).stop()
    explain_first(["No explanation: `f` in a.py, line 1."], sent_back=True)
    assert _stop_lines() - stops_made == set()


def sign_in_lost(hub: Hub, context: PrContext[Hub]) -> None:
    """The sign-in secret is gone while a feature holds the running slot."""
    hub.queued(ISSUE)
    hub.add_labels(ISSUE, ["ai:running"])
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("GITHUB_ACTIONS", "true")
        patch.delenv("CLAUDE_CODE_OAUTH_TOKEN")
        claim(context, ISSUE, hops=1, dispatch=lambda feature, hops: None)


def pr_not_ready(hub: Hub, context: PrContext[Hub]) -> None:
    """GitHub refuses to mark the finished PR ready."""

    class Refuses(Hub):
        """GitHub without the right to mark a PR ready."""

        def add_labels(self, pr: int, labels: list[str]) -> None:
            """Refuse only the label for a finished PR."""
            if "ai:ready-to-merge" in labels:
                raise GitHubError("GitHub answered 403")
            super().add_labels(pr, labels)

    stuck = Refuses(hub.issues)
    stuck.queued(ISSUE)
    stuck.add_pr(PR, ISSUE)
    keep = pipeline_plan.next_move
    pipeline_plan.next_move = lambda state, fresh=False: next_move(STATES["ready to merge"])
    try:
        step(replace(context, github=stuck), Claude(), [])
    finally:
        pipeline_plan.next_move = keep


def by_hand_fails(hub: Hub, context: PrContext[Hub]) -> None:
    """A step on the computer failed."""
    failed = Outcome(code=1)
    failed.warn("Claude stopped.")
    tell_owner(context, "spec", ISSUE, failed)


def by_hand_unreadable(hub: Hub, context: PrContext[Hub]) -> None:
    """A step on the computer ran, and someone broke the findings list."""
    hub.add_pr(PR, ISSUE)
    hub.add_labels(PR, ["owner:ai"])
    hub.create_comment(PR, "<!-- harness-ledger v1 project=example -->\n```json\nbroken\n```")
    tell_owner(context, "review", PR, Outcome())


# The words of the message -------------------------------------------------------------------------


@pytest.mark.spec053_AC2
def test_the_spec_approval_is_one_sentence_with_the_comment() -> None:
    message = next_move(STATES["spec to approve"]).message
    assert actions(message) == ["Comment `/approve-spec` to approve the acceptance criteria."]


@pytest.mark.spec053_AC2
def test_two_disputes_are_two_numbered_sentences_and_need_no_run_next() -> None:
    findings = (finding("R1", "disputed"), finding("R3", "disputed"))
    message = next_move(replace(CHECKED, findings=findings)).message
    first, second = message.split("**R3")
    assert "`/uphold R1`" in first and "`/dismiss R1`" in first
    assert "`/uphold R3`" in second and "`/dismiss R3`" in second
    assert "/run-next" not in message


@pytest.mark.spec053_AC2
def test_a_stop_that_does_not_carry_on_by_itself_ends_with_run_next() -> None:
    message = for_pipeline(Stop(("Do this.",), "Because."))
    assert message == (
        "Your turn.\n\nWhat you do now\n\n1. Do this.\n2. Comment `/run-next` to carry on.\n\n"
        "Why: Because."
    )


@pytest.mark.spec053_AC2
def test_a_fix_that_changed_nothing_shows_what_the_team_said() -> None:
    move = next_move(STATES["fix changed nothing"]).with_last("The frozen test is wrong.")
    assert "The frozen test is wrong." in move.message


@pytest.mark.spec053_AC2
def test_the_owner_answers_and_carries_on_in_one_comment(hub: Hub, context: PrContext[Hub]) -> None:
    team_asks(hub, context)
    assert actions(asking(hub, ISSUE)[0]) == [
        "Answer the team's questions in one comment that starts with `/run-next`."
    ]


@pytest.mark.spec053_AC2
@pytest.mark.parametrize("cause", RUNS, ids=lambda cause: cause.__name__)
def test_doing_what_the_message_says_carries_on(
    hub: Hub, context: PrContext[Hub], cause: Cause
) -> None:
    cause(hub, context)
    message = asking(hub, RUNS[cause])[0]
    command = "/run-next" if "/run-next" in message else "/fix" if "/fix" in message else ""
    assert bool(command) == (cause is not changes_settings)
    if cause is pr_closed:
        hub.prs[PR] = replace(hub.prs[PR], state="open")
    if cause in (unreadable, carried_on_too_early):
        broken = next(c for c in hub.comments(PR) if "broken" in c.body)
        hub.update_comment(broken.id, Ledger().to_comment("example"))
    if command:
        before = len(asking(hub, PR))
        comment(context, RUNS[cause], command, "next" if command == "/run-next" else "gate")
        # The next step starts, or the reopened PR waits at its next gate and says so.
        assert "ai:queued" in hub.labels(ISSUE) or len(asking(hub, PR)) > before


# Words the message never holds.
FORBIDDEN = (r"\bharness-[a-z]", r"\buvx?\b", r"(?i)description", r"(?i)\blabel")


@pytest.mark.spec053_AC3
@pytest.mark.parametrize("name", STATES)
def test_a_stop_of_a_pr_names_no_command_description_or_label(name: str) -> None:
    message = next_move(STATES[name]).message
    assert not [word for word in FORBIDDEN if re.search(word, message)]


@pytest.mark.spec053_AC3
@pytest.mark.parametrize("cause", RUNS, ids=lambda cause: cause.__name__)
def test_a_stop_of_a_run_names_no_command_description_or_label(
    hub: Hub, context: PrContext[Hub], cause: Cause
) -> None:
    cause(hub, context)
    message = asking(hub, RUNS[cause])[0]
    assert not [word for word in FORBIDDEN if re.search(word, message)]


# A step on the owner's computer -------------------------------------------------------------------


def done() -> Outcome:
    """A step that ended well."""
    return Outcome(last_message="All done.")


@pytest.mark.spec053_AC4
def test_on_the_computer_the_same_text_is_posted_and_shown(
    hub: Hub, context: PrContext[Hub]
) -> None:
    hub.add_labels(ISSUE, ["ai:needs-human"])
    outcome = done()
    tell_owner(context, "spec", ISSUE, outcome)
    (message,) = asking(hub, ISSUE)
    assert message in outcome.stdout
    assert actions(message) == [
        "Answer the team's questions in a comment here.",
        "Run `/vidhi:run 1` in Claude Code to carry on.",
    ]
    assert "/run-next" not in message
    assert hub.labels(ISSUE) == ("ai:needs-human",)


@pytest.mark.spec053_AC4
def test_on_the_computer_a_gate_is_told_and_no_label_changes(
    hub: Hub, context: PrContext[Hub]
) -> None:
    spec_pr(hub)
    before = hub.labels(PR), hub.labels(ISSUE)
    tell_owner(context, "spec-review", PR, done())
    assert actions(asking(hub, PR)[0]) == [
        "Comment `/approve-spec` to approve the acceptance criteria.",
        "Run `/vidhi:run 2` in Claude Code to carry on.",
    ]
    assert (hub.labels(PR), hub.labels(ISSUE)) == before


@pytest.mark.spec053_AC4
def test_on_the_computer_nothing_is_said_while_the_next_step_can_run(
    hub: Hub, context: PrContext[Hub]
) -> None:
    spec_pr(hub, spec_finding("S1", "open"))
    outcome = done()
    tell_owner(context, "spec-review", PR, outcome)
    assert asking(hub, PR) == []
    assert outcome.stdout == ""


@pytest.mark.spec053_AC4
def test_on_the_computer_a_failed_step_says_why(hub: Hub, context: PrContext[Hub]) -> None:
    by_hand_fails(hub, context)
    message = asking(hub, ISSUE)[0]
    assert actions(message) == ["Run `/vidhi:run 1` in Claude Code to carry on."]
    assert "Claude stopped." in message


@pytest.mark.spec053_AC4
def test_a_pr_that_is_not_the_teams_gets_no_message(hub: Hub, context: PrContext[Hub]) -> None:
    hub.add_pr(PR, ISSUE)
    tell_owner(context, "review", PR, done())
    assert asking(hub, PR) == []


# Findings in the message, and the way out ---------------------------------------------------------


@pytest.mark.spec053_AC9
def test_a_finding_is_named_with_what_is_wrong_on_one_line() -> None:
    long = "The limit is missing.\nIt was asked for in AC2. " + "More words. " * 40
    state = STATES["fix rounds spent"]
    message = next_move(
        replace(state, findings=(replace(finding("R2", "accepted"), evidence=long),))
    ).message
    line = next(line for line in message.splitlines() if "R2: " in line)
    assert "R2: The limit is missing" in line
    assert "..." not in message


@pytest.mark.spec053_AC10
def test_an_accepted_spec_finding_goes_back_when_the_owner_carries_on(
    hub: Hub, context: PrContext[Hub]
) -> None:
    hub.add_labels(ISSUE, ["ai:pipeline"])
    spec_pr(hub, spec_finding("S2"), steps=("spec-review", "spec-answer"))
    comment(context, PR, "/run-next", "next")
    claude = Claude()
    step(context, claude, [])
    assert claude.calls == ["/vidhi:spec-answer 2"]


@pytest.mark.spec053_AC10
def test_the_team_tries_only_once_more() -> None:
    assert next_move(TRIED_ONCE).step is None
    assert next_move(TRIED_ONCE, fresh=True).step == "spec-answer"
    assert next_move(TRIED_TWICE, fresh=True).step is None


@pytest.mark.spec053_AC11
def test_after_the_second_try_the_owner_can_dismiss_it(hub: Hub, context: PrContext[Hub]) -> None:
    hub.add_labels(ISSUE, ["ai:pipeline"])
    spec_pr(hub, spec_finding("S2"), steps=("spec-review", "spec-answer", "spec-answer"))
    comment(context, PR, "/run-next", "next")
    message = asking(hub, PR)[-1]
    assert "Comment `/dismiss S2`" in message
    assert "S2: AC2 has no failure case." in message
    assert "The owner edits the title." in message
    comment(context, PR, "/dismiss S2 not needed", "gate")
    assert load_ledger(hub, context.project, PR).get("S2").status == "dismissed"
    assert "ai:queued" in hub.labels(ISSUE)


@pytest.mark.spec053_AC11
@pytest.mark.parametrize(
    ("steps", "found"),
    [
        (("spec-review", "spec-answer"), spec_finding("S2")),
        (("spec-review", "spec-answer", "spec-answer"), finding("R2", "accepted")),
    ],
)
def test_any_other_finding_nobody_disputed_is_not_dismissed(
    hub: Hub, context: PrContext[Hub], steps: tuple[str, ...], found: Finding
) -> None:
    spec_pr(hub, found, steps=steps)
    hub.create_comment(PR, f"/dismiss {found.id}", OWNER)
    apply_owner_commands(context, pr=PR)
    assert load_ledger(hub, context.project, PR).get(found.id).status == "accepted"
    assert "changed nothing" in said(hub, PR)


# The letters --------------------------------------------------------------------------------------


@pytest.mark.spec053_AC7
@pytest.mark.parametrize(
    ("name", "letter"),
    [("spec-review", "S"), ("qa", "D"), ("review", "R"), ("review-tests", "T"),
     ("bug-check", "T")],
)  # fmt: skip
def test_a_new_finding_has_the_letter_of_its_step(
    hub: Hub, context: PrContext[Hub], name: str, letter: str
) -> None:
    hub.add_pr(PR, ISSUE)
    for tried in "SDRTQ":
        item = {
            "id": f"{tried}1", "step": name, "round": 1, "blocking": False, "confidence": "high",
            "rule": "AC1", "file": None, "line_start": None, "line_end": None, "evidence": "x",
        }  # fmt: skip
        outcome = add_findings(context, pr=PR, findings_json=json.dumps([item]), changed={})
        assert (outcome.code == 0) == (tried == letter), tried
        assert outcome.code == 0 or f"start with {letter}" in outcome.stderr
    assert [f.id for f in load_ledger(hub, context.project, PR).findings] == [f"{letter}1"]


@pytest.mark.spec053_AC7
@pytest.mark.parametrize(
    ("path", "ids"),
    [("skills/spec-review/SKILL.md", "`S1`"), ("skills/qa/SKILL.md", "`D1`")],
)
def test_the_instructions_name_the_new_letters(path: str, ids: str) -> None:
    text = (SOURCE.parents[1] / path).read_text(encoding="utf-8")
    assert ids in text
    assert "`Q1`" not in text


@pytest.mark.spec053_AC8
def test_comments_on_an_older_q_finding_still_work(hub: Hub, context: PrContext[Hub]) -> None:
    old = spec_finding("Q1", "disputed", blocking=False)
    spec_pr(hub, old, spec_finding("Q2", "open", blocking=False))
    hub.create_comment(PR, "block Q2", OWNER)
    hub.create_comment(PR, "/dismiss Q1", OWNER)
    hub.create_comment(PR, "/root Q2 plan", OWNER)
    apply_owner_commands(context, pr=PR)
    ledger = load_ledger(hub, context.project, PR)
    assert ledger.get("Q1").status == "dismissed"
    assert ledger.get("Q2").blocking
    assert ledger.get("Q2").root_step == "plan"


# Answers on the same line -------------------------------------------------------------------------


@pytest.mark.spec053_AC5
def test_answers_on_the_same_line_carry_on(hub: Hub, context: PrContext[Hub]) -> None:
    team_asks(hub, context)
    comment(context, ISSUE, "/run-next 1 yes, 2 b", "next")
    assert "ai:queued" in hub.labels(ISSUE)


def test_the_text_for_the_computer_has_no_way_on_when_the_work_is_done() -> None:
    stop = Stop(("Press **Merge pull request**.",), "All steps are done.", then="nothing")
    for text in (for_computer(stop, PR), for_pipeline(stop)):
        assert text == (
            "Your turn.\n\nWhat you do now\n\nPress **Merge pull request**.\n\n"
            "Why: All steps are done."
        )
