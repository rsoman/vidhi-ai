"""The lead engineer challenges a plan before the owner is asked to approve it (spec 046)."""

import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from tests.conftest import git, plan_opening
from tests.fakes import BOT, FakeGitHub, with_result
from tests.test_pipeline import Hub
from tests.test_plan_standing import plan_finding
from tests.test_review_on_github import _ok
from vidhi.core.commands import owner_command_pattern
from vidhi.core.context import PrContext
from vidhi.core.ledger import Finding, Ledger, LedgerError, save_ledger
from vidhi.core.markers import Marker
from vidhi.core.pipeline import PrState, Trigger, next_move
from vidhi.core.plan_gate import promise_problems
from vidhi.core.problem_text import explain
from vidhi.core.project import Project, load_project
from vidhi.core.steps import STEP_ROLES
from vidhi.services.gates import GateInput, gate_refusal
from vidhi.services.owner_commands import FindingMove, add_findings, load_ledger, move_finding
from vidhi.services.pipeline import accept
from vidhi.services.run_step import ClaudeRun, run_step

ROOT = Path(__file__).resolve().parent.parent
OWNER = "the-owner"
APPROVERS = frozenset({OWNER})
TRUSTED = frozenset({BOT, OWNER})
APPROVE = "/approve-plan"
SPEC = "specs/001-greeting.md"
PLAN = "docs/plans/001-greeting.md"
SPEC_TEXT = """# 001: Greeting

- **Plan review:** needed

## Acceptance criteria

- **AC1** The user sees a greeting.
"""
SMALL = SPEC_TEXT.replace("needed", "not needed")
PLAN_TEXT = f"""# Plan 001

{plan_opening()}## Promises

1. The greeting comes from one function.

## Changes

One function.

## Tests

- AC1, Promise 1: greets by name.
"""
ANSWERS = """### How this can fail

The name may be empty.

### A simpler approach

No, this is the simplest one. No findings.
"""
SELF_CHECK = "## Self-check\n\n### What else uses this\n\nNothing.\n\n### P1\n\nTried: holds."
NOT_READ = "This approval does not count: the lead engineer has not read this plan yet."
STILL_OPEN = "This approval does not count while plan findings are open (P1)."
NOT_FINISHED = "The plan challenge did not finish, so it recorded no findings."
Claude = Callable[[list[str], dict[str, str]], str]


def _record(step: str, head: str = "") -> str:
    """A finished run record, cut down to the fields that are read."""
    commit = f"head={head} " if head else ""
    return (
        f"<!-- harness-run v1 project=example role=engineer step={step} round=1 outcome=ok "
        f"{commit}-->"
    )


PLANNED = (BOT, _record("plan"))
CHALLENGED = (BOT, _record("plan-challenge"))


@pytest.fixture
def project(example_repo: Path) -> Project:
    """The example project from conftest."""
    return load_project(example_repo)


def _github(
    *comments: tuple[str, str], findings: tuple[Finding, ...] = (), spec: str = SPEC_TEXT
) -> FakeGitHub:
    """A PR with an approved spec, these findings and these (author, body) comments."""
    github = FakeGitHub(files=[SPEC])
    github.contents[SPEC] = spec
    github.post_as(OWNER, "/approve-spec")
    if findings:
        save_ledger(github, pr=7, ledger=Ledger(findings), project="example")
    for author, body in comments:
        github.post_as(author, body)
    return github


def _context(project: Project, github: FakeGitHub) -> PrContext[FakeGitHub]:
    """The PR as the services see it."""
    return PrContext(project, github, APPROVERS, TRUSTED)


def _refusal(step: str, github: FakeGitHub, project: Project) -> str:
    """Why the step may not start, "" when it may."""
    gate = GateInput(step, _context(project, github), 7, github.comments(7))
    return gate_refusal(gate) or ""


def _bodies(github: FakeGitHub) -> str:
    """Every comment on the PR as one text."""
    return "\n".join(c.body for c in github.comments(7))


def _claude(during: Callable[[], object], *, ok: bool = True) -> Claude:
    """A stand-in for Claude that does something, then finishes or reaches its turn cap."""

    def run(command: list[str], env: dict[str, str]) -> str:
        during()
        return _ok().stdout if ok else '{"type": "result", "subtype": "error_max_turns"}'

    return run


def _marker(step: str) -> Marker:
    """A finished run, as the pipeline reads it."""
    return Marker("run", "ex", {"step": step, "head": "h", "outcome": "ok"})


WAITING = PrState(spec_approved=True, head="h", plan_posted=True)
READ = replace(WAITING, plan_challenged=True)


# The order of the steps --------------------------------------------------------------------------


@pytest.mark.spec046_AC1
def test_the_lead_engineer_runs_the_challenge() -> None:
    assert STEP_ROLES["plan-challenge"] == "lead-engineer"


@pytest.mark.spec046_AC1
def test_the_challenge_comes_between_the_plan_and_the_approval() -> None:
    assert next_move(WAITING).step == "plan-challenge"
    asked = next_move(READ)
    assert asked.step is None
    assert APPROVE in asked.message
    assert "challenge" in asked.message


@pytest.mark.spec046_AC1
def test_a_request_to_revise_goes_first() -> None:
    assert next_move(replace(WAITING, revision_waiting=True)).step == "plan"


@pytest.mark.spec046_AC1
@pytest.mark.parametrize("step", ["plan-challenge", "tests"])
def test_by_hand_the_steps_keep_the_same_order(project: Project, step: str) -> None:
    waiting = _github(PLANNED)
    assert (_refusal(step, waiting, project) == "") is (step == "plan-challenge")
    done = _github(PLANNED, CHALLENGED, (OWNER, APPROVE))
    assert (_refusal(step, done, project) == "") is (step == "tests")


@pytest.mark.spec046_AC1
def test_there_is_nothing_to_challenge_before_a_plan(project: Project) -> None:
    assert "No plan" in _refusal("plan-challenge", _github(), project)


@pytest.mark.spec046_AC1
def test_a_challenge_waits_for_the_answers_and_the_revision(project: Project) -> None:
    open_one = _github(PLANNED, CHALLENGED, findings=(plan_finding(),))
    assert "plan step" in _refusal("plan-challenge", open_one, project)
    asked = _github(PLANNED, CHALLENGED, (OWNER, "/revise-plan\nWhy?"))
    assert "plan step" in _refusal("plan-challenge", asked, project)


@pytest.mark.spec046_AC8
def test_a_small_spec_goes_from_the_plan_to_the_tests(project: Project) -> None:
    assert next_move(replace(WAITING, plan_review=False)).step == "tests"
    github = _github(PLANNED, spec=SMALL)
    assert _refusal("tests", github, project) == ""
    assert "needs no plan review" in _refusal("plan-challenge", github, project)


@pytest.mark.spec046_AC4
def test_open_plan_findings_go_to_the_plan_step_not_to_triage_or_fix() -> None:
    for status in ("open", "accepted", "upheld"):
        found = replace(READ, plan_to_answer=("P1",), findings=(plan_finding(status=status),))
        assert next_move(found).step == "plan"


@pytest.mark.spec046_AC3
def test_a_leftover_plan_finding_never_starts_the_code_steps() -> None:
    small = replace(WAITING, plan_review=False, findings=(plan_finding(status="accepted"),))
    assert next_move(small).step == "tests"


@pytest.mark.spec046_AC4
def test_a_rejected_finding_waits_for_the_owner() -> None:
    move = next_move(replace(READ, findings=(plan_finding(status="disputed"),)))
    assert move.step is None
    assert "/uphold" in move.message
    assert "P1" in move.message


@pytest.mark.spec046_AC6
def test_the_third_challenge_with_an_open_finding_stops() -> None:
    three = [_marker("plan-challenge")] * 3
    state = replace(READ, records=three, plan_to_answer=("P1",), findings=(plan_finding(),))
    stopped = next_move(state)
    assert stopped.step is None
    assert stopped.message == (
        "Your turn.\n\nWhat you do now\n\n1. Comment `/fix` to allow one more round, or close the "
        "PR to end the work.\n2. Comment `/revise-plan` to have the engineer answer the "
        "findings.\n3. Or rule on each problem below, with one of the comments under it.\n\n"
        "Problems to decide:\n\n"
        + explain(plan_finding())
        + "\n\nWhy: The plan was challenged as often as it may. Still open: 1."
    )
    assert next_move(replace(state, unused_fix=frozenset({"plan-challenge"}))).step == "plan"
    assert next_move(replace(state, records=three[:2])).step == "plan"


@pytest.mark.spec046_AC6
def test_a_plan_revised_after_the_cap_is_still_challenged() -> None:
    state = replace(WAITING, records=[_marker("plan-challenge")] * 3)
    assert next_move(state).step == "plan-challenge"


# The findings ------------------------------------------------------------------------------------


def _found(**changes: object) -> dict[str, object]:
    """One plan finding as the lead engineer hands it over."""
    base: dict[str, object] = {
        "id": "P1",
        "step": "plan-challenge",
        "round": 1,
        "blocking": False,
        "confidence": "high",
        "rule": "promise 3",
        "file": PLAN,
        "line_start": None,
        "line_end": None,
        "evidence": "Commands are parsed by text, which quoting defeats.",
    }
    return {**base, **changes}


def _add(project: Project, github: FakeGitHub, *findings: dict[str, object]) -> int:
    """Hand findings to the record and return the exit code."""
    text = json.dumps(list(findings))
    return add_findings(_context(project, github), pr=7, findings_json=text, changed={}).code


@pytest.mark.spec046_AC3
@pytest.mark.parametrize("rule", ["promise 3", "Promise 3", "AC2"])
def test_a_plan_finding_is_kept_in_the_findings_record(project: Project, rule: str) -> None:
    github = _github(PLANNED)
    assert _add(project, github, _found(rule=rule)) == 0
    assert load_ledger(github, project, 7).get("P1").rule == rule


@pytest.mark.spec046_AC3
@pytest.mark.parametrize(
    "changes",
    [{"rule": None}, {"rule": "readable-code"}, {"id": "R1"}, {"step": "review"}, {"bug": True}],
)
def test_a_plan_finding_must_name_a_promise_or_a_criterion(
    project: Project, changes: dict[str, object]
) -> None:
    github = _github(PLANNED)
    assert _add(project, github, _found(**changes)) == 1
    assert load_ledger(github, project, 7).findings == ()


@pytest.mark.spec046_AC3
def test_a_second_problem_with_a_promise_is_not_taken_for_a_repeat(project: Project) -> None:
    github = _github(PLANNED, findings=(plan_finding(status="resolved"),))
    assert _add(project, github, _found(id="P2")) == 0
    assert "ai:stuck" not in github.labels


@pytest.mark.spec046_AC4
def test_a_plan_finding_cannot_be_deferred() -> None:
    with pytest.raises(LedgerError, match="revise the plan or reject"):
        Ledger((plan_finding(),)).move("P1", "deferred")


@pytest.mark.spec046_AC4
def test_the_engineer_does_not_close_a_finding_on_its_own_plan(project: Project) -> None:
    github = _github(PLANNED, findings=(plan_finding(status="accepted"),))
    move = FindingMove("P1", "resolved", "done")
    assert move_finding(_context(project, github), move, pr=7, role="engineer").code == 1
    assert move_finding(_context(project, github), move, pr=7, role="lead-engineer").code == 0


@pytest.mark.spec046_AC4
def test_the_owner_rules_on_a_rejected_plan_finding(project: Project) -> None:
    github = _github(PLANNED, CHALLENGED, findings=(plan_finding(status="disputed"),))
    github.post_as(OWNER, "/dismiss P1: the guard blocks this already")
    run_step("tests", 7, _context(project, github), ClaudeRun(_claude(lambda: None)))
    assert load_ledger(github, project, 7).get("P1").status == "dismissed"


@pytest.mark.spec046_AC4
def test_no_role_may_rule_on_a_plan_finding() -> None:
    assert owner_command_pattern().search("block P1")


# What a plan run must leave behind ---------------------------------------------------------------


def _plan_run(
    repo: Path, findings: tuple[Finding, ...], during: Callable[[PrContext[FakeGitHub]], None]
) -> tuple[FakeGitHub, int]:
    """Run the plan step on a PR that has a challenged plan with these findings."""
    for name, text in ((SPEC, SPEC_TEXT), (PLAN, PLAN_TEXT)):
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "Spec and plan")
    github = _github(PLANNED, CHALLENGED, findings=findings)
    context = _context(load_project(repo), github)
    claude = with_result(github, "plan", _claude(lambda: during(context)))
    return github, run_step("plan", 7, context, ClaudeRun(claude, repo=repo)).code


def _revise(repo: Path) -> None:
    """Commit a change to the plan."""
    with (repo / PLAN).open("a", encoding="utf-8") as plan:
        plan.write("\nParsed as a list, not as text.\n")
    git(repo, "commit", "-qam", "Revise the plan")


@pytest.mark.spec046_AC4
def test_every_finding_is_accepted_with_a_change_or_rejected(git_repo: Path) -> None:
    def answer(context: PrContext[FakeGitHub]) -> None:
        _revise(git_repo)
        move_finding(context, FindingMove("P1", "accepted", "changed"), pr=7, role="engineer")
        move_finding(context, FindingMove("P2", "disputed", "AC1 says so"), pr=7, role="engineer")
        context.github.create_comment(7, SELF_CHECK)

    _, code = _plan_run(git_repo, (plan_finding("P1"), plan_finding("P2")), answer)
    assert code == 0


@pytest.mark.spec046_AC4
def test_a_finding_without_an_answer_fails_the_step(git_repo: Path) -> None:
    github, code = _plan_run(git_repo, (plan_finding(),), lambda _: _revise(git_repo))
    assert code == 1
    assert "P1 has no answer" in _bodies(github)


@pytest.mark.spec046_AC4
def test_a_finding_accepted_without_a_change_fails_the_step(git_repo: Path) -> None:
    def accept_only(context: PrContext[FakeGitHub]) -> None:
        move_finding(context, FindingMove("P1", "accepted", "yes"), pr=7, role="engineer")

    github, code = _plan_run(git_repo, (plan_finding(),), accept_only)
    assert code == 1
    assert "P1 was accepted, but the plan did not change" in _bodies(github)


@pytest.mark.spec046_AC10
@pytest.mark.parametrize(
    ("promises", "tests", "problems"),
    [
        ("1. A.\n2. B.", "- Promise 1: a.\n- AC1, Promise 2: b.", []),
        ("1. A.", "- Promise 1: no test, because it is a wording choice.", []),
        (
            "1. A.\n2. B.\n3. C.",
            "- Promise 1: a.\n- Promise 2: b.\n- Promise 30: c.",
            ["The plan has no planned test for promise 3. Add one, or say why none is possible."],
        ),
        (
            "1. A.",
            "- Promise 1:",
            ["The plan has no planned test for promise 1. Add one, or say why none is possible."],
        ),
        ("", "- AC1: a.", ["The plan has no numbered promises under `## Promises`."]),
    ],
)
def test_each_promise_has_a_planned_test_or_a_reason(
    promises: str, tests: str, problems: list[str]
) -> None:
    text = f"# Plan\n\n## Promises\n\n{promises}\n\n## Tests\n\n{tests}\n\n## Risks\n\nNone.\n"
    assert promise_problems(text) == problems


@pytest.mark.spec046_AC10
def test_a_promise_without_a_test_fails_the_plan_step(git_repo: Path) -> None:
    def forget(_: PrContext[FakeGitHub]) -> None:
        text = PLAN_TEXT.replace("\n## Changes", "2. It is quick to read.\n\n## Changes")
        (git_repo / PLAN).write_text(text, encoding="utf-8")
        git(git_repo, "commit", "-qam", "Plan")

    github, code = _plan_run(git_repo, (), forget)
    assert code == 1
    assert "no planned test for promise 2" in _bodies(github)


# What a challenge must leave behind --------------------------------------------------------------


def _challenge(
    project: Project, github: FakeGitHub, *, says: str = "", finds: bool = False, ok: bool = True
) -> int:
    """Run the challenge with a lead engineer that says and finds this."""

    def work() -> None:
        if finds:
            assert _add(project, github, _found()) == 0
        if says:
            github.create_comment(7, says)

    run = ClaudeRun(_claude(work, ok=ok))
    return run_step("plan-challenge", 7, _context(project, github), run).code


@pytest.mark.spec046_AC2
@pytest.mark.spec046_AC1
def test_a_challenge_with_both_answers_opens_the_way_to_the_approval(project: Project) -> None:
    github = _github(PLANNED)
    assert _challenge(project, github, says=ANSWERS) == 0
    assert APPROVE in _refusal("tests", github, project)
    github.post_as(OWNER, APPROVE)
    assert _refusal("tests", github, project) == ""


@pytest.mark.spec046_AC2
@pytest.mark.parametrize(
    ("says", "message"),
    [
        ("", "does not say how the approach can fail"),
        (ANSWERS.replace("How this can fail", "Summary"), "how the approach can fail"),
        (ANSWERS.replace("The name may be empty.", ""), "how the approach can fail"),
        (ANSWERS.split("### A simpler")[0], "whether a simpler approach"),
    ],
)
def test_a_challenge_without_both_answers_is_not_finished(
    project: Project, says: str, message: str
) -> None:
    github = _github(PLANNED)
    assert _challenge(project, github, says=says, finds=True) == 1
    assert message in _bodies(github)
    assert NOT_FINISHED in _bodies(github)
    assert load_ledger(github, project, 7).findings == ()


@pytest.mark.spec046_AC2
def test_an_answer_from_an_earlier_challenge_does_not_count(project: Project) -> None:
    github = _github(PLANNED, (BOT, ANSWERS), CHALLENGED, PLANNED)
    assert _challenge(project, github) == 1


@pytest.mark.spec046_AC9
def test_an_unfinished_challenge_records_nothing_and_says_so(project: Project) -> None:
    kept = plan_finding("P9", "resolved")
    github = _github(PLANNED, findings=(kept,))
    assert _challenge(project, github, says=ANSWERS, finds=True, ok=False) == 1
    assert load_ledger(github, project, 7).findings == (kept,)
    assert _bodies(github).count(NOT_FINISHED) == 1
    assert "outcome=stuck" in _bodies(github)
    assert "plan-challenge" in _refusal("tests", github, project)


@pytest.mark.spec046_AC9
def test_a_run_with_no_result_also_records_nothing(project: Project) -> None:
    github = _github(PLANNED)

    def cut_short(command: list[str], env: dict[str, str]) -> str:
        _add(project, github, _found())
        return ""

    outcome = run_step("plan-challenge", 7, _context(project, github), ClaudeRun(cut_short))
    assert outcome.code == 1
    assert load_ledger(github, project, 7).findings == ()
    assert NOT_FINISHED in _bodies(github)


# An approval that comes too early ----------------------------------------------------------------


@pytest.mark.spec046_AC7
def test_an_approval_before_the_challenge_gets_one_reply(project: Project) -> None:
    github = _github(PLANNED, (OWNER, APPROVE))
    for _ in range(2):
        _challenge(project, github, says=ANSWERS)
    run_step("tests", 7, _context(project, github), ClaudeRun(_claude(lambda: None)))
    assert _bodies(github).count(NOT_READ) == 1
    assert APPROVE in _refusal("tests", github, project)


@pytest.mark.spec046_AC7
def test_an_approval_with_an_open_finding_gets_one_reply(project: Project) -> None:
    disputed = (plan_finding(status="disputed"),)
    github = _github(PLANNED, CHALLENGED, (OWNER, APPROVE), findings=disputed)
    assert "P1" in _refusal("tests", github, project)
    for _ in range(2):
        run_step("tests", 7, _context(project, github), ClaudeRun(_claude(lambda: None)))
    assert _bodies(github).count(STILL_OPEN) == 1


@pytest.mark.spec046_AC7
def test_a_ruling_does_not_bring_an_early_approval_to_life(project: Project) -> None:
    disputed = (plan_finding(status="disputed"),)
    github = _github(PLANNED, CHALLENGED, (OWNER, APPROVE), findings=disputed)
    github.post_as(OWNER, "/dismiss P1")
    run_step("tests", 7, _context(project, github), ClaudeRun(_claude(lambda: None)))
    assert STILL_OPEN in _bodies(github)
    assert APPROVE in _refusal("tests", github, project)


@pytest.mark.spec046_AC7
def test_a_replaced_approval_gets_no_reply(project: Project) -> None:
    github = _github(PLANNED, CHALLENGED, (OWNER, APPROVE), PLANNED, CHALLENGED)
    run_step("tests", 7, _context(project, github), ClaudeRun(_claude(lambda: None)))
    assert "does not count" not in _bodies(github)


class ReviewedHub(Hub):
    """A pipeline GitHub whose spec asks for a plan review."""

    def file_text(self, path: str, ref: str) -> str | None:
        """The spec's text, whatever is asked for."""
        return SPEC_TEXT


@pytest.mark.spec046_AC7
@pytest.mark.parametrize(
    ("bodies", "status", "reply", "queued"),
    [
        ([_record("plan")], None, NOT_READ, True),
        (
            [_record("plan"), _record("plan-challenge")],
            "disputed",
            STILL_OPEN,
            False,
        ),
        ([_record("plan"), _record("plan-challenge")], None, None, True),
    ],
)
def test_the_pipeline_answers_an_early_approval_at_once(
    example_repo: Path,
    bodies: list[str],
    status: str | None,
    reply: str | None,
    queued: bool,
) -> None:
    hub = ReviewedHub()
    hub.add_issue(1, "ai:pipeline")
    hub.add_pr(2, 1)
    hub.create_comment(2, "/approve-spec", "owner")
    if status:
        ledger = Ledger((plan_finding(status=status),))
        hub.create_comment(2, ledger.to_comment("example"))
    for body in bodies:
        hub.create_comment(2, body)
    hub.create_comment(2, APPROVE, "owner")
    context = PrContext(load_project(example_repo), hub, frozenset({"owner"}), frozenset({BOT}))
    accepted = accept(context, Trigger("gate", 2, hub.comments(2)[-1], on_pr=True))
    replies = [c.body.splitlines()[2] for c in hub.comments(2) if "does not count" in c.body]
    assert replies == ([reply] if reply else [])
    assert accepted.queued is queued


@pytest.mark.spec046_AC7
def test_an_approval_is_queued_when_the_findings_record_cannot_be_read(example_repo: Path) -> None:
    """The run then says on the PR what is wrong with the record."""
    hub = ReviewedHub()
    hub.add_issue(1, "ai:pipeline")
    hub.add_pr(2, 1)
    hub.create_comment(2, "<!-- harness-ledger v1 project=example -->\nbroken")
    hub.create_comment(2, APPROVE, "owner")
    context = PrContext(load_project(example_repo), hub, frozenset({"owner"}), frozenset({BOT}))
    assert accept(context, Trigger("gate", 2, hub.comments(2)[-1], on_pr=True)).queued


# What the team is told ---------------------------------------------------------------------------


def _words(*parts: str) -> str:
    """A team file's text on one line, lower case."""
    return " ".join(ROOT.joinpath(*parts).read_text(encoding="utf-8").split()).lower()


@pytest.mark.spec046_AC2
@pytest.mark.spec046_AC3
@pytest.mark.spec046_AC5
@pytest.mark.parametrize(
    "rule",
    [
        "### how this can fail",
        "### a simpler approach",
        "also when you have no finding",
        "promise 3",
        "only what changed since",
        "still open",
        "you change no file",
    ],
)
def test_the_challenge_skill_holds_its_rules(rule: str) -> None:
    assert rule in _words("skills", "plan-challenge", "SKILL.md")


@pytest.mark.spec046_AC4
@pytest.mark.spec046_AC10
def test_the_plan_skill_answers_findings_and_numbers_promises() -> None:
    text = _words("skills", "plan", "SKILL.md")
    assert "plan-challenge" in text
    assert "disputed" in text
    assert "## promises" in text
    assert "## promises" in _words("templates", "plan.md")


@pytest.mark.spec046_AC1
def test_the_run_command_knows_the_step() -> None:
    assert "plan-challenge" in _words("skills", "run", "SKILL.md")
