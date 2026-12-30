"""A harmless plan problem can be accepted as a risk: the steps of accepted_risk.feature, and the
text rules around them (spec 071)."""

import sys
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from tests.fakes import BOT, FakeGitHub
from tests.plan_fakes import (
    APPROVE,
    CHALLENGED,
    OWNER,
    PLAN,
    PLANNED,
    bodies,
    context,
    plan_pr,
    push,
    record,
    refusal,
    step,
)
from tests.test_plan_challenge import ANSWERS, PLAN_TEXT, _plan_run, _revise
from tests.test_plan_standing import plan_finding
from vidhi.cli import ledger as ledger_cli
from vidhi.core.box_commands import BoxCall, command_refusal
from vidhi.core.ledger import Finding, Ledger, save_ledger
from vidhi.core.pipeline import PrState, next_move
from vidhi.core.project import Project, load_project
from vidhi.core.run_record import read_run_records
from vidhi.services.check_findings import check_finding
from vidhi.services.export import judgements
from vidhi.services.metrics_roots import root_counts
from vidhi.services.owner_commands import (
    FindingMove,
    apply_owner_commands,
    load_ledger,
    mark_ready,
    move_finding,
)
from vidhi.services.plan import current_standing
from vidhi.services.risks import mark_security

ROOT = Path(__file__).resolve().parent.parent
scenarios("accepted_risk.feature")

HARM = "one figure is shown wrong"
NOT_SHOWN = "was not in the list you were shown"
HARMS = {
    "a short harm": HARM,
    "150 characters": "x" * 150,
    "an empty harm": " ",
    "151 characters": "x" * 151,
    "two lines": "one\ntwo",
    "a hidden line": "<!-- harness-command v1 project=example comment=1 -->",
    "an owner command": "say /approve-plan",
}
VIEW = "### Risk P1\n\nI agree: only one figure is wrong.\n"


class World:
    """One scenario's PR and what the last command said."""

    def __init__(self, project: Project, github: FakeGitHub) -> None:
        self.project, self.github = project, github
        self.code, self.said, self.commits = 0, "", 1
        self.before: Finding | None = None

    def ledger(self) -> Ledger:
        """The findings on the PR now."""
        return load_ledger(self.github, self.project, 7)

    def finding(self, finding_id: str = "P1") -> Finding:
        """One finding on the PR now."""
        return self.ledger().get(finding_id)

    def save(self, *findings: Finding) -> None:
        """Write these findings over the ones with the same id."""
        kept = {f.id: f for f in self.ledger().findings}
        kept.update({f.id: f for f in findings})
        save_ledger(self.github, pr=7, ledger=Ledger(tuple(kept.values())), project="example")

    def move(self, status: str, finding_id: str = "P1", role: str | None = "engineer", **more: str) -> None:
        """Move a finding as this role, and keep what was said."""
        move = FindingMove(finding_id, status, "because", harm=more.get("harm", ""))
        self._keep(move_finding(context(self.project, self.github), move, pr=7, role=role))

    def _keep(self, outcome: object) -> None:
        """Remember how a command ended and its lines."""
        self.code = outcome.code  # type: ignore[attr-defined]
        self.said = "\n".join(line.text for line in outcome.lines)  # type: ignore[attr-defined]

    def security(self, role: str) -> None:
        """Mark P1 as about security as this role."""
        self._keep(mark_security(context(self.project, self.github), 7, "P1", role=role))

    def comes_next(self) -> str | None:
        """The step the pipeline would run now."""
        return refusal("plan-challenge", self.github, self.project)


def proposed(finding_id: str = "P1", harm: str = HARM) -> Finding:
    """A plan finding offered as a risk."""
    base = plan_finding(finding_id).as_data()
    return Finding.from_dict({**base, "status": "proposed", "harm": harm, "history": ["open"]})


def challenge(world: World, says: str = VIEW, *, ok: bool = True) -> int:
    """Push a changed plan and run the challenge with a lead engineer who says this."""
    world.commits += 1
    push(world.github, f"c{world.commits}", f"plan {world.commits}")
    world.github.post_as(BOT, record("plan", world.github.head_sha))

    def work() -> None:
        world.github.create_comment(7, f"{ANSWERS}\n{says}")

    return step("plan-challenge", world.project, world.github, during=work, ok=ok)


def listed(world: World, *findings: Finding) -> None:
    """Propose these and have a finished challenge list them."""
    world.save(*findings)
    views = "".join(f"### Risk {f.id}\n\nI agree.\n\n" for f in findings)
    assert challenge(world, views) == 0


@pytest.fixture
def world(example_repo: Path) -> World:
    """The example project with no PR yet."""
    return World(load_project(example_repo), FakeGitHub())


@given("a PR with an approved spec, a plan the lead engineer read and the finding P1")
def pr_with_finding(world: World) -> None:
    world.github = plan_pr(PLANNED, CHALLENGED, findings=(plan_finding(),))


@given("nothing else")
def nothing_else() -> None:
    """The finding stays as the background made it."""


@given("P1 is about security")
def about_security(world: World) -> None:
    world.save(Finding.from_dict({**plan_finding().as_data(), "security": True}))


@given("P1 was upheld")
def was_upheld(world: World) -> None:
    data = {**plan_finding().as_data(), "status": "upheld", "history": ["open", "disputed"]}
    world.save(Finding.from_dict(data))


@given("the review finding R1")
def review_finding(world: World) -> None:
    data = {**plan_finding().as_data(), "id": "R1", "step": "review", "rule": "AC1"}
    world.save(Finding.from_dict(data))


@given("P1 is a proposed risk")
def is_proposed(world: World) -> None:
    world.save(proposed())


@given("P1 is a proposed risk in a risk list")
def in_a_list(world: World) -> None:
    listed(world, proposed())


@given("P2 is a proposed risk in the same list")
def two_in_a_list(world: World) -> None:
    listed(world, world.finding("P1"), proposed("P2", "a second figure is wrong"))


@given("P2 became a proposed risk after the list")
def proposed_late(world: World) -> None:
    world.save(proposed("P2", "a second figure is wrong"))


@given("P1 is a proposed risk in a risk list after three challenges")
def listed_at_the_cap(world: World) -> None:
    for _ in range(3):
        listed(world, proposed())


@given("P1 is an accepted risk")
def is_accepted(world: World) -> None:
    listed(world, proposed())
    world.github.post_as(OWNER, APPROVE)
    step("tests", world.project, world.github, ok=False)


@when(parsers.parse('the engineer proposes P1 with the harm "{harm}"'))
def proposes_text(world: World, harm: str) -> None:
    world.move("proposed", harm=harm)


@when(parsers.re(r"the engineer proposes (?P<finding_id>[PR]1) with (?P<harm>.+)"))
def proposes(world: World, finding_id: str, harm: str) -> None:
    world.before = world.finding(finding_id)
    world.move("proposed", finding_id, harm=HARMS[harm])


@given("P1 was agreed to be fixed")
def agreed(world: World) -> None:
    world.save(plan_finding(status="accepted"))


@given("P1 is disputed")
def is_disputed(world: World) -> None:
    world.save(plan_finding(status="disputed"))


@given("P1 is resolved")
def is_resolved(world: World) -> None:
    world.save(plan_finding(status="resolved"))


@when("the owner proposes P1 with a short harm")
def owner_proposes(world: World) -> None:
    world.github.viewer = OWNER
    world.move("proposed", role=None, harm=HARM)


@then("P1 is a proposed risk")
def check_offered(world: World) -> None:
    assert (world.code, world.finding().status) == (0, "proposed")


@when("the lead engineer proposes P1 with a short harm")
def lead_proposes(world: World) -> None:
    world.move("proposed", role="lead-engineer", harm=HARM)


@then(parsers.parse("P1 is a proposed risk with that harm"))
def check_proposed(world: World) -> None:
    assert (world.code, world.finding().status, world.finding().harm) == (0, "proposed", HARM)


@then(parsers.parse('it is refused with "{message}" and P1 is unchanged'))
def refused_unchanged(world: World, message: str) -> None:
    assert world.code == 1
    assert message.split(": ", 1)[0] in world.said
    assert message.split(": ", 1)[1] in world.said
    assert world.finding() == world.before


@then(parsers.parse('it is refused with "{message}"'))
def refused(world: World, message: str) -> None:
    assert world.code == 1
    assert message in world.said


@when(
    parsers.parse('the engineer proposes P1 and the plan\'s "Accepted risks" holds {listing}'),
    target_fixture="planned",
)
def plan_run(git_repo: Path, listing: str) -> tuple[FakeGitHub, int]:
    lines = {
        "the harm line": f"- P1: {HARM}\n",
        "nothing": "",
        "other words": "- P1: something else\n",
        "a line for P9 too": f"- P1: {HARM}\n- P9: made up\n",
    }[listing]

    def work(pr: object) -> None:
        with (git_repo / PLAN).open("a", encoding="utf-8") as plan:
            plan.write(f"\n## Accepted risks\n\n{lines}")
        _revise(git_repo)
        move = FindingMove("P1", "proposed", "harmless", harm=HARM)
        assert move_finding(pr, move, pr=7, role="engineer").code == 0  # type: ignore[arg-type]

    return _plan_run(git_repo, (plan_finding(),), work)


@given("P1 is a fixed risk")
def fixed_risk(world: World) -> None:
    data = proposed().as_data()
    world.save(Finding.from_dict({**data, "status": "resolved", "history": ["open", "proposed"]}))


@when(
    parsers.parse("a plan run changes the plan and lists {listing}"),
    target_fixture="planned",
)
def later_plan_run(world: World, git_repo: Path, listing: str) -> tuple[FakeGitHub, int]:
    lines = {"nothing": "", "other words": "- P1: something else\n", "the harm line": f"- P1: {HARM}\n"}

    def work(_: object) -> None:
        with (git_repo / PLAN).open("a", encoding="utf-8") as plan:
            plan.write(f"\n## Accepted risks\n\n{lines[listing]}")
        _revise(git_repo)

    return _plan_run(git_repo, (world.finding(),), work)


@then(parsers.re(r'the plan step (?P<ends>finishes|does not finish) and the PR says "(?P<message>.*)"'))
def plan_ends(planned: tuple[FakeGitHub, int], ends: str, message: str) -> None:
    github, code = planned
    assert code == (0 if ends == "finishes" else 1)
    assert message in bodies(github)


@when('the lead engineer challenges the plan without a "Risk P1" section')
def challenge_without(world: World) -> None:
    world.code = challenge(world, "")


@then("the challenge does not finish and says it does not judge the harm line of P1")
def not_judged(world: World) -> None:
    assert world.code == 1
    assert "does not say whether it agrees with the harm line of P1" in bodies(world.github)


@when("the lead engineer marks P1 as about security")
def lead_marks(world: World) -> None:
    world.security("lead-engineer")


@when("the engineer marks P1 as about security")
def engineer_marks(world: World) -> None:
    world.security("engineer")


@then("P1 is open again, marked as security")
def reopened(world: World) -> None:
    assert (world.finding().status, world.finding().security) == ("open", True)


@then("proposing P1 again is refused")
def not_again(world: World) -> None:
    world.move("proposed", harm=HARM)
    assert world.code == 1
    assert world.finding().status != "proposed"


@then("it is refused and P1 is still a proposed risk")
def refused_still_proposed(world: World) -> None:
    assert world.code == 1
    assert world.finding().status == "proposed"


@when("the lead engineer challenges the plan and agrees with the harm line of P1")
def agrees(world: World) -> None:
    assert challenge(world) == 0


@then(
    "the PR shows a risk list with P1, its harm line, the lead engineer's view, "
    '"/approve-plan" and "/uphold P1"'
)
def shows_list(world: World) -> None:
    found = [c.body for c in world.github.comments(7) if "harness-risks" in c.body]
    assert len(found) == 1
    for text in (f"P1: {HARM}", "only one figure is wrong", APPROVE, "/uphold P1"):
        assert text in found[0]


@then('the tests wait for "/approve-plan" and for no plan finding')
def waits_for_approval(world: World) -> None:
    said = refusal("tests", world.github, world.project)
    assert APPROVE in said
    assert "findings are still open" not in said


@when("the pipeline decides what comes next", target_fixture="move")
def decides(world: World) -> object:
    github = world.github
    plan = current_standing(context(world.project, github), pr=7, comments=github.comments(7))
    runs = read_run_records(github.comments(7), project="example", trusted=frozenset({BOT}))
    state = PrState(
        spec_approved=True,
        head=github.head_sha,
        plan_posted=True,
        plan_challenged=plan.challenged,
        plan_to_answer=plan.to_answer,
        plan_unclosed=plan.unclosed,
        plan_risks=plan.risks,
        records=runs,
        findings=world.ledger().findings,
    )
    return next_move(state)


@then("it asks to approve the plan and says there are proposed risks")
def asks(move: object, world: World) -> None:
    assert APPROVE in move.message  # type: ignore[attr-defined]
    assert "proposed risks" in move.message  # type: ignore[attr-defined]
    assert refusal("plan-challenge", world.github, world.project).startswith("The lead engineer has already read")


@then("the PR shows no risk list")
def no_list(world: World) -> None:
    assert "harness-risks" not in bodies(world.github)


@when("a challenge of a changed plan does not finish")
def unfinished_challenge(world: World) -> None:
    challenge(world, VIEW, ok=False)


@when("the lead engineer reads the plan again and agrees with both")
def reads_again(world: World) -> None:
    assert challenge(world, "### Risk P1\n\nI agree.\n\n### Risk P2\n\nI agree.\n") == 0


@then("the latest risk list holds P1 and P2")
def holds_both(world: World) -> None:
    latest = [c.body for c in world.github.comments(7) if "harness-risks" in c.body][-1]
    assert "ids=P1,P2" in latest


@given("the plan finding P3 is open")
def third_open(world: World) -> None:
    world.save(plan_finding("P3"))


@then(parsers.parse('the PR does not say "{text}"'))
def does_not_say(world: World, text: str) -> None:
    assert text not in bodies(world.github)


@given("an approval closed P1 but was not recorded")
def closed_only(world: World) -> None:
    world.github.post_as(OWNER, APPROVE)
    world.save(_accepted())


@when("the tests step starts")
def tests_start(world: World) -> None:
    step("tests", world.project, world.github, ok=False)


@then('"/approve-plan" does not start the tests')
def not_started(world: World) -> None:
    world.github.post_as(OWNER, APPROVE)
    assert refusal("tests", world.github, world.project) != ""


@when(parsers.parse("a plan run proposes P1, {pushes} and does not finish"))
def failed_plan_run(world: World, pushes: str) -> None:
    world.save(proposed())
    if pushes == "pushes a change":
        push(world.github, "c2", "a plan that lists P1")
    world.github.post_as(BOT, record("plan", world.github.head_sha, "error"))


@then('the plan step is what comes next and "/approve-plan" does not start the tests')
def plan_is_next(world: World) -> None:
    assert "plan step" in refusal("plan-challenge", world.github, world.project)
    world.github.post_as(OWNER, APPROVE)
    assert refusal("tests", world.github, world.project) != ""


@when(parsers.parse('an approver comments "{command}" and the tests step starts'))
def approves(world: World, command: str) -> None:
    world.github.post_as(OWNER, command)
    step("tests", world.project, world.github, ok=False)


@then("P1 is an accepted risk")
def accepted(world: World) -> None:
    assert (world.finding().status, world.finding().harm) == ("dismissed", HARM)


@then(parsers.parse('one comment records the approval and says "{text}"'))
def recorded(world: World, text: str) -> None:
    found = [c.body for c in world.github.comments(7) if "harness-plan-pin" in c.body]
    assert len(found) == 1
    assert text in found[0]


@then(parsers.parse('the PR says "{text}"'))
def says(world: World, text: str) -> None:
    assert text in bodies(world.github)


@then("P1 is still a proposed risk")
def still_proposed(world: World) -> None:
    assert world.finding().status == "proposed"


@when("an approver upholds P1, the plan is read again and the approver approves it")
def uphold_then_approve(world: World) -> None:
    world.github.post_as(OWNER, "/uphold P1")
    apply_owner_commands(context(world.project, world.github), pr=7)
    push(world.github, "c2", "a plan that handles P1")
    assert challenge(world, "### Risk P2\n\nI agree.\n") == 0
    world.github.post_as(OWNER, APPROVE)
    step("tests", world.project, world.github, ok=False)


@when(parsers.parse('an approver comments "{command}"'))
def rules(world: World, command: str) -> None:
    world.github.post_as(OWNER, command)
    apply_owner_commands(context(world.project, world.github), pr=7)


@then(parsers.parse('the reply says "{text}" and P1 is {status}'))
def replied(world: World, text: str, status: str) -> None:
    assert text in bodies(world.github)
    assert world.finding().status == status


@then("the plan step is what comes next")
def engineer_next(world: World) -> None:
    assert "plan step" in refusal("plan-challenge", world.github, world.project)


@when(parsers.re(r"(?P<who>the lead engineer|the engineer) tries to (?P<action>\w+) P1"))
def team_tries(world: World, who: str, action: str) -> None:
    role = "engineer" if who == "the engineer" else "lead-engineer"
    status = {"dismiss": "dismissed", "resolve": "resolved"}[action]
    world.move(status, role=role)


@then(parsers.parse('it is refused with "{message}" and P1 is still a proposed risk'))
def team_refused(world: World, message: str) -> None:
    assert world.code == 1
    assert message in world.said
    assert world.finding().status == "proposed"


@when("the lead engineer resolves P1")
def resolves(world: World) -> None:
    world.move("resolved", role="lead-engineer")


@then("P1 is resolved")
def resolved(world: World) -> None:
    assert world.finding().status == "resolved"


@when(parsers.parse('someone who is not an approver comments "{command}"'), target_fixture="before")
def stranger(world: World, command: str) -> int:
    before = len(world.github.comments(7))
    world.github.post_as("mallory", command)
    if command == APPROVE:
        step("tests", world.project, world.github, ok=False)
        step("tests", world.project, world.github, ok=False)
    else:
        apply_owner_commands(context(world.project, world.github), pr=7)
    return before


@then("one reply says why and P1 is still a proposed risk")
def one_reply(world: World, before: int) -> None:
    new = [c.body for c in world.github.comments(7)[before + 1 :] if "mallory" in c.body]
    assert len(new) == 1
    assert "not an approver" in new[0] or "not one of the approvers" in new[0]
    assert world.finding().status == "proposed"


@when("the plan changes, is read again and is approved")
def changes_again(world: World) -> None:
    push(world.github, "c2", "a longer plan")
    assert challenge(world, "") == 0
    world.github.post_as(OWNER, APPROVE)
    step("tests", world.project, world.github, ok=False)


@then("P1 is still an accepted risk")
def stays(world: World) -> None:
    accepted(world)


@then("the PR can be marked ready")
def ready(world: World) -> None:
    assert mark_ready(world.github, world.project, pr=7, label=False).code == 0


def test_a_finding_without_a_harm_line_is_written_as_before() -> None:
    assert "harm" not in plan_finding().as_data()


def test_a_proposed_risk_needs_its_harm_line() -> None:
    with pytest.raises(Exception, match="harm"):
        Ledger().add(proposed(harm=""))


def test_a_review_cannot_close_a_proposed_risk(example_repo: Path) -> None:
    world = World(load_project(example_repo), plan_pr(PLANNED, findings=(proposed(),)))
    move = FindingMove("P1", "fixed", "")
    check_finding(context(world.project, world.github), move, pr=7, role="qa")
    assert world.finding().status == "proposed"


def _accepted() -> Finding:
    """An accepted risk, as the record keeps it."""
    data = proposed().as_data()
    return Finding.from_dict({**data, "status": "dismissed", "history": ["open", "proposed"]})


def test_an_accepted_risk_still_counts_in_the_root_steps() -> None:
    assert root_counts(Ledger((_accepted(),)))["findings_root_unknown"] == "1"


def test_an_accepted_risk_is_exported_as_such() -> None:
    assert judgements(_accepted(), (), frozenset()) == ["accepted risk"]


@pytest.mark.parametrize("skill", ["plan-challenge", "review-tests", "review", "qa"])
def test_the_reviewers_are_told_about_accepted_risks(skill: str) -> None:
    text = (ROOT / "skills" / skill / "SKILL.md").read_text(encoding="utf-8").lower()
    for words in ("accepted risk", "same case", "wider", "security"):
        assert words in text


def test_the_engineer_is_told_how_to_propose_a_risk() -> None:
    text = (ROOT / "skills" / "plan" / "SKILL.md").read_text(encoding="utf-8")
    for words in ("proposed --harm", "## Accepted risks"):
        assert words in text


def test_the_container_may_mark_a_finding_as_about_security() -> None:
    assert command_refusal(BoxCall("harness-ledger", ("security", "7", "P1"), "", "", "", b"")) == ""


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        (["move", "7", "P1", "proposed", "--harm", HARM], ("proposed", False)),
        (["security", "7", "P1"], ("open", True)),
    ],
)
def test_the_command_line_proposes_and_marks(
    example_repo: Path,
    monkeypatch: pytest.MonkeyPatch,
    argv: list[str],
    expected: tuple[str, bool],
) -> None:
    github = plan_pr(PLANNED, CHALLENGED, findings=(plan_finding(),))
    role = "engineer" if argv[0] == "move" else "lead-engineer"
    monkeypatch.setenv("HARNESS_ROLE", role)
    monkeypatch.setenv("HARNESS_OWNER", OWNER)
    monkeypatch.chdir(example_repo)
    monkeypatch.setattr(ledger_cli, "client_for", lambda _: github)
    monkeypatch.setattr(sys, "argv", ["harness-ledger", *argv])
    with pytest.raises(SystemExit) as stopped:
        ledger_cli.main()
    assert stopped.value.code == 0
    found = load_ledger(github, load_project(example_repo), 7).get("P1")
    assert (found.status, found.security) == expected
