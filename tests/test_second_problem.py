"""On a second problem in one part of a plan the owner chooses (spec 075)."""

import json
from pathlib import Path
from typing import Any

import pytest

from tests.conftest import git
from tests.fakes import BOT, FakeGitHub, with_result
from tests.plan_fakes import (
    OWNER,
    PLANNED,
    bodies,
    context,
    plan_pr,
    push,
    record,
    refusal,
    step,
)
from tests.test_plan_challenge import ANSWERS, PLAN, PLAN_TEXT, SPEC, SPEC_TEXT, _claude
from tests.test_plan_standing import plan_finding
from vidhi.core.box_commands import PROGRAMS
from vidhi.core.github import Issue
from vidhi.core.guard import also_writes, decide
from vidhi.core.ledger import Finding, Ledger, save_ledger
from vidhi.core.project import Project, load_project
from vidhi.services.owner_commands import (
    FindingMove,
    add_findings,
    apply_owner_commands,
    load_ledger,
    move_finding,
)
from vidhi.services.part_plan import files_opened_for_the_spec
from vidhi.services.parts import hold_finding
from vidhi.services.pipeline_plan import pr_move
from vidhi.services.questions import answered, ask
from vidhi.services.run_step import ClaudeRun, run_step

PART = "reading descriptions"
POINTS = {"get": "one rule", "adds": "a module", "risk": "a new case", "wrong": "if rare"}
NOT_SAID = "The plan challenge does not say whether P2 is a second problem."


def choice(**more: Any) -> dict[str, Any]:
    """The lead engineer's three options for a second problem, changed as asked."""
    full: dict[str, Any] = {
        "redesign": dict(POINTS),
        "drop": dict(POINTS),
        "accept": dict(POINTS),
        "recommended": "drop",
        "why": "it keeps failing",
        "harm": "one figure is shown wrong",
    }
    full.update(more)
    return {name: value for name, value in full.items() if value is not None}


def new_finding(finding_id: str = "P2", second_of: str | None = "P1", **more: Any) -> Any:
    """A finding the challenge adds. second_of None leaves the part out altogether."""
    data = plan_finding(finding_id).as_data()
    if second_of is not None:
        call: dict[str, Any] = {"part": PART, "second_of": second_of}
        if second_of:
            call["choice"] = choice()
        data["part_call"] = call
    data.update(more)
    return data


class Pr:
    """One PR with a plan that the lead engineer challenges."""

    def __init__(self, project: Project, *findings: Finding) -> None:
        self.project, self.commits = project, 1
        self.github = plan_pr(PLANNED, findings=findings or (plan_finding(),))

    def challenge(self, *found: Any, ok: bool = True) -> int:
        """Change the plan and run a challenge that adds these findings."""
        self.commits += 1
        push(self.github, f"c{self.commits}", f"plan {self.commits}")
        self.github.post_as(BOT, record("plan", self.github.head_sha))

        def work() -> None:
            if found:
                add_findings(
                    context(self.project, self.github),
                    pr=7,
                    findings_json=json.dumps(found),
                    changed={},
                )
            self.github.create_comment(7, ANSWERS)

        return step("plan-challenge", self.project, self.github, during=work, ok=ok)

    def plan_run(self) -> None:
        """A plan run that changes the plan and finishes."""
        self.commits += 1
        push(self.github, f"c{self.commits}", f"plan {self.commits}")
        self.github.post_as(BOT, record("plan", self.github.head_sha))

    def says(self, body: str, author: str = OWNER) -> str:
        """Post a comment, apply the owner's commands and give what was added after it."""
        self.github.post_as(author, body)
        before = len(self.github.comments(7))
        apply_owner_commands(context(self.project, self.github), pr=7)
        return "\n".join(c.body for c in self.github.comments(7)[before:])

    def finding(self, finding_id: str = "P2") -> Finding:
        """One finding as it is now."""
        return load_ledger(self.github, self.project, 7).get(finding_id)

    def questions(self) -> list[str]:
        """Every comment that asks a part question."""
        return [c.body for c in self.github.comments(7) if "<!-- harness-part v1" in c.body]

    def next_step(self) -> Any:
        """What the pipeline would do now."""
        pr = self.github.pull_request(7)
        seen = context(self.project, self.github)
        return pr_move(seen, Issue(7, (), "open"), pr, fresh=False, tell=False)  # type: ignore[arg-type]

    def engineer(self, status: str, finding_id: str = "P2") -> int:
        """The engineer tries to move a finding."""
        move = FindingMove(finding_id, status, "because", harm="small")
        seen = context(self.project, self.github)
        return move_finding(seen, move, pr=7, role="engineer").code


@pytest.fixture
def pr(example_repo: Path) -> Pr:
    """A PR whose plan already has the finding P1."""
    return Pr(load_project(example_repo))


@pytest.fixture
def asked(pr: Pr) -> Pr:
    """A PR on which P2 was found to be a second problem after P1."""
    assert pr.challenge(new_finding()) == 0
    return pr


def test_a_challenge_that_does_not_say_does_not_finish(pr: Pr) -> None:
    assert pr.challenge(new_finding(second_of=None)) == 1
    assert NOT_SAID in bodies(pr.github)
    assert [f.id for f in load_ledger(pr.github, pr.project, 7).findings] == ["P1"]


@pytest.mark.parametrize("earlier", ["P9", "P2", "R1"])
def test_a_second_problem_needs_an_earlier_plan_finding(pr: Pr, earlier: str) -> None:
    assert pr.challenge(new_finding(second_of=earlier)) == 1
    assert f"after {earlier}" in bodies(pr.github)


def test_a_finding_rejected_as_wrong_is_no_first_problem(example_repo: Path) -> None:
    wrong = {**plan_finding().as_data(), "status": "dismissed", "history": ["open", "disputed"]}
    pr = Pr(load_project(example_repo), Finding.from_dict(wrong))
    assert pr.challenge(new_finding()) == 1


@pytest.mark.parametrize("option", ["redesign", "drop", "accept"])
def test_every_option_needs_its_four_points(pr: Pr, option: str) -> None:
    short = {name: words for name, words in POINTS.items() if name != "risk"}
    call = {"part": PART, "second_of": "P1", "choice": choice(**{option: short})}
    assert pr.challenge(new_finding(part_call=call)) == 1
    assert f"Option {option} of P2 does not say what can go wrong." in bodies(pr.github)


def test_accept_needs_a_harm_line_and_a_recommendation_is_needed(pr: Pr) -> None:
    call = {"part": PART, "second_of": "P1", "choice": choice(harm="", recommended="")}
    assert pr.challenge(new_finding(part_call=call)) == 1
    said = bodies(pr.github)
    assert "harm" in said and "recommend" in said


def test_one_question_names_both_problems_and_every_option(asked: Pr) -> None:
    [question] = asked.questions()
    assert "P2 is a second problem in reading descriptions, after P1." in question
    assert "1. " in question and "Recommended: `drop`" in question
    for words in (
        "redesign",
        "drop",
        "accept",
        "What you get",
        "What it adds",
        "What can go wrong",
    ):
        assert words in question
    assert "When the recommendation would be wrong" in question
    assert "one figure is shown wrong" in question
    assert "harness-questions v1 project=example step=plan" in question


def test_an_unfinished_challenge_asks_nothing(pr: Pr) -> None:
    pr.challenge(new_finding(), ok=False)
    assert pr.questions() == []


def test_two_findings_in_one_part_get_one_question(pr: Pr) -> None:
    third = new_finding("P3", "P2")
    del third["part_call"]["choice"]
    assert pr.challenge(new_finding(), third) == 0
    assert len(pr.questions()) == 1


def test_the_question_comes_before_the_limit_on_rounds(pr: Pr) -> None:
    pr.challenge()
    pr.challenge()
    pr.challenge(new_finding())
    move = pr.next_step()
    assert move.step is None
    assert "question on P2" in move.message and "challenged as often" not in move.message


def test_no_approval_counts_and_the_tests_wait(asked: Pr) -> None:
    said = asked.says("/approve-plan")
    step("tests", asked.project, asked.github, ok=False)
    assert "This approval does not count while the question on P2 is open." in (
        said + bodies(asked.github)
    )
    assert refusal("tests", asked.github, asked.project)


@pytest.mark.parametrize("status", ["accepted", "disputed", "proposed"])
def test_the_engineer_cannot_answer_a_held_finding(asked: Pr, status: str) -> None:
    assert asked.engineer(status) == 1
    assert asked.engineer(status, "P1") == 1
    assert asked.finding().status == "open"


def test_the_engineer_cannot_strike_the_question(asked: Pr) -> None:
    outcome = answered(context(asked.project, asked.github), 7, [1])
    assert outcome.code == 1
    assert "Recommended" in asked.questions()[0] and "~~" not in asked.questions()[0]


def test_an_answer_from_anyone_else_gets_one_reply(asked: Pr) -> None:
    said = asked.says("/run-next 1 drop", author="stranger")
    assert "ignored" in said
    assert asked.says("thanks") == ""
    assert asked.finding().part_call.chosen == ""  # type: ignore[union-attr]


@pytest.mark.parametrize("answer", ["1 maybe", "1 drop or redesign"])
def test_an_answer_without_one_option_asks_again(asked: Pr, answer: str) -> None:
    said = asked.says(f"/run-next {answer}")
    assert "1. " in said and "Recommended: `drop`" in said
    assert asked.finding().part_call.chosen == ""  # type: ignore[union-attr]


@pytest.mark.parametrize("command", ["/run-next", "/revise-plan"])
def test_an_answer_runs_the_plan_step(asked: Pr, command: str) -> None:
    asked.github.post_as(BOT, record("plan", asked.github.head_sha))
    assert asked.next_step().step is None
    asked.says(f"{command} 1 redesign")
    assert asked.finding().part_call.chosen == "redesign"  # type: ignore[union-attr]
    assert "~~" in asked.questions()[0]
    assert asked.next_step().step == "plan"


def test_an_answer_allows_one_more_challenge(pr: Pr) -> None:
    pr.challenge()
    pr.challenge()
    pr.challenge(new_finding())
    pr.says("/run-next 1 redesign")
    assert pr.next_step().step == "plan"
    pr.plan_run()
    assert pr.next_step().step == "plan-challenge"


def test_accept_makes_an_accepted_risk_and_the_plan_lists_it(asked: Pr) -> None:
    asked.says("/run-next 1 accept")
    finding = asked.finding()
    assert finding.is_accepted_risk and finding.harm == "one figure is shown wrong"
    assert asked.finding("P1").status == "open"
    assert asked.next_step().step == "plan"


def test_no_approval_counts_until_the_accepted_risk_is_in_the_plan(example_repo: Path) -> None:
    fixed = {**plan_finding().as_data(), "status": "resolved", "history": ["open", "accepted"]}
    pr = Pr(load_project(example_repo), Finding.from_dict(fixed))
    pr.challenge(new_finding())
    pr.says("/run-next 1 accept")
    pr.says("/approve-plan")
    assert refusal("tests", pr.github, pr.project)


def test_security_cannot_be_accepted(asked: Pr) -> None:
    marked = Finding.from_dict({**asked.finding().as_data(), "security": True})
    save_ledger(asked.github, pr=7, ledger=Ledger((asked.finding("P1"), marked)), project="example")
    said = asked.says("/run-next 1 accept")
    assert "P2 is about security and cannot be accepted." in said
    assert "**accept**" not in said and "**redesign**" in said
    assert asked.finding().status == "open"


def test_others_first_leaves_the_question_open(asked: Pr) -> None:
    asked.says("/run-next 1 others first")
    assert asked.finding().part_call.chosen == "others"  # type: ignore[union-attr]
    assert "~~" not in asked.questions()[0]
    assert refusal("tests", asked.github, asked.project)


def test_dismissing_the_second_problem_withdraws_the_question(asked: Pr) -> None:
    asked.says("/dismiss P2")
    assert "~~" in asked.questions()[0]
    assert asked.engineer("accepted", "P1") == 0


def test_the_lead_engineer_marking_it_fixed_withdraws_the_question(asked: Pr) -> None:
    move = FindingMove("P2", "resolved", "gone")
    seen = context(asked.project, asked.github)
    assert move_finding(seen, move, pr=7, role="lead-engineer").code == 0
    assert "~~" in asked.questions()[0]


def test_hold_asks_again_and_keeps_the_answer_from_coming_back(asked: Pr) -> None:
    asked.says("/run-next 1 drop")
    seen = context(asked.project, asked.github)
    assert hold_finding(seen, 7, "P2", "Nothing is left to build.", role="engineer").code == 0
    assert "Nothing is left to build." in bodies(asked.github)
    assert "~~" not in asked.questions()[0]
    asked.says("thanks")
    assert asked.finding().part_call.chosen == ""  # type: ignore[union-attr]
    asked.says("/run-next 1 redesign")
    assert asked.finding().part_call.chosen == "redesign"  # type: ignore[union-attr]


def test_a_drop_lapses_the_spec_approval_until_it_is_given_again(asked: Pr) -> None:
    asked.says("/run-next 1 drop")
    assert not refusal("plan", asked.github, asked.project)
    assert asked.next_step().step == "plan"
    asked.plan_run()
    assert "/approve-spec" in refusal("tests", asked.github, asked.project)
    assert "/approve-spec" in asked.next_step().message
    asked.github.post_as(OWNER, "/approve-spec")
    assert asked.next_step().step == "plan-challenge"


def test_a_drop_run_that_dies_can_be_run_again(asked: Pr) -> None:
    asked.says("/run-next 1 drop")
    asked.github.contents[SPEC] = "# 001\n\n- **AC2** Something else.\n"
    asked.github.post_as(BOT, record("plan", asked.github.head_sha, outcome="stuck"))
    assert not refusal("plan", asked.github, asked.project)
    assert asked.next_step().step == "plan"


def test_findings_without_a_part_are_written_as_before(pr: Pr) -> None:
    assert "part_call" not in pr.finding("P1").as_data()


def _plan_step(repo: Path, answer: str, work: Any) -> tuple[FakeGitHub, int]:
    """Run the plan step for real after the owner answered the question with this."""
    (repo / SPEC).parent.mkdir(parents=True, exist_ok=True)
    (repo / PLAN).parent.mkdir(parents=True, exist_ok=True)
    (repo / SPEC).write_text(SPEC_TEXT, encoding="utf-8")
    (repo / PLAN).write_text(PLAN_TEXT, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "Spec and plan")
    pr = Pr(load_project(repo))
    assert pr.challenge(new_finding()) == 0
    pr.says(f"/run-next {answer}")
    seen = context(pr.project, pr.github)
    claude = with_result(pr.github, "plan", _claude(lambda: work(pr)))
    return pr.github, run_step("plan", 7, seen, ClaudeRun(claude, repo=repo)).code


def _change(repo: Path, name: str, text: str) -> None:
    """Add to a file and commit it."""
    with (repo / name).open("a", encoding="utf-8") as file:
        file.write(text)
    git(repo, "commit", "-qam", f"Change {name}")


def _no_criteria_affected(pr: Pr) -> None:
    """The plan step says that no criterion changes."""
    pr.github.create_comment(7, "### Criteria affected\n\nnone")


def _accept_both(pr: Pr, *ids: str) -> None:
    """The engineer says these findings are right."""
    for finding_id in ids:
        assert pr.engineer("accepted", finding_id) == 0
    checked = "## Self-check\n\n### What else uses this\n\nNothing."
    checked += "".join(f"\n\n### {finding_id}\n\nOk." for finding_id in ids)
    pr.github.create_comment(7, checked)


@pytest.mark.parametrize("answer, code", [("1 drop", 0), ("1 redesign", 1)])
def test_only_a_drop_may_change_the_spec_and_name_no_criterion(
    git_repo: Path, answer: str, code: int
) -> None:
    def work(pr: Pr) -> None:
        _change(git_repo, SPEC, "\n## Notes\n\nOne thing less.\n")
        _change(git_repo, PLAN, "\n## Redesigned parts\n\n- P2: read as a list.\n")
        _accept_both(pr, "P1", "P2")
        _no_criteria_affected(pr)

    github, result = _plan_step(git_repo, answer, work)
    assert result == code
    assert ('says "none" for the criteria' in bodies(github)) is bool(code)


def test_a_redesign_says_what_it_replaces(git_repo: Path) -> None:
    def work(pr: Pr) -> None:
        _change(git_repo, PLAN, "\nRead as a list.\n")
        _accept_both(pr, "P1", "P2")

    github, result = _plan_step(git_repo, "1 redesign", work)
    assert result == 1
    assert "Redesigned parts" in bodies(github)


def test_others_first_answers_the_rest_only(git_repo: Path) -> None:
    def work(pr: Pr) -> None:
        _change(git_repo, PLAN, "\nRead as a list.\n")
        _no_criteria_affected(pr)

    github, result = _plan_step(git_repo, "1 others first", work)
    assert result == 0
    assert "has no answer" not in bodies(github)


@pytest.mark.parametrize("command", ["/run-next\n1 drop", "/revise-plan\n1 drop\nAnd say so."])
def test_an_answer_may_be_below_the_command(asked: Pr, command: str) -> None:
    asked.says(command)
    assert asked.finding().part_call.chosen == "drop"  # type: ignore[union-attr]


@pytest.mark.parametrize(
    "answer", ["1 do not drop", "1 do not accept", "1 I will not drop it", "drop"]
)
def test_an_answer_that_is_not_plain_asks_again(asked: Pr, answer: str) -> None:
    said = asked.says(f"/run-next {answer}")
    assert "Recommended: `drop`" in said
    assert "Do nothing" not in said
    assert asked.finding().part_call.chosen == ""  # type: ignore[union-attr]
    assert asked.says("thanks") == ""


def test_the_newest_answer_wins(asked: Pr) -> None:
    asked.github.post_as(OWNER, "/run-next 1 drop")
    asked.says("/run-next 1 redesign")
    assert asked.finding().part_call.chosen == "redesign"  # type: ignore[union-attr]


def test_a_long_harm_line_is_refused_by_the_challenge(pr: Pr) -> None:
    call = {"part": PART, "second_of": "P1", "choice": choice(harm="x" * 151)}
    assert pr.challenge(new_finding(part_call=call)) == 1
    assert "harm line" in bodies(pr.github)


def test_security_marked_later_takes_accept_off_every_copy(asked: Pr) -> None:
    marked = Finding.from_dict({**asked.finding().as_data(), "security": True})
    save_ledger(asked.github, pr=7, ledger=Ledger((asked.finding("P1"), marked)), project="example")
    asked.says("/run-next 1 accept")
    assert all("**accept**" not in question for question in asked.questions())


def test_a_failed_challenge_does_not_lose_the_question(asked: Pr) -> None:
    asked.commits += 1
    push(asked.github, "c9", "plan 9")
    asked.github.post_as(BOT, record("plan", "c9"))
    seen = context(asked.project, asked.github)

    def work() -> None:
        move = FindingMove("P2", "resolved", "gone")
        assert move_finding(seen, move, pr=7, role="lead-engineer").code == 0

    step("plan-challenge", asked.project, asked.github, during=work, ok=False)
    assert asked.finding().status == "open"
    asked.says("/run-next 1 redesign")
    assert asked.finding().part_call.chosen == "redesign"  # type: ignore[union-attr]


def test_a_finished_challenge_that_resolves_it_withdraws_the_question(asked: Pr) -> None:
    asked.commits += 1
    push(asked.github, "c9", "plan 9")
    asked.github.post_as(BOT, record("plan", "c9"))
    seen = context(asked.project, asked.github)

    def work() -> None:
        move_finding(seen, FindingMove("P2", "resolved", "gone"), pr=7, role="lead-engineer")
        asked.github.create_comment(7, ANSWERS)

    step("plan-challenge", asked.project, asked.github, during=work)
    assert all("~~" in question for question in asked.questions())


def test_the_choice_moves_to_another_second_problem_of_the_part(pr: Pr) -> None:
    third = new_finding("P3", "P2")
    del third["part_call"]["choice"]
    pr.challenge(new_finding(), third)
    pr.says("/dismiss P2")
    assert pr.finding("P3").part_call.choice  # type: ignore[union-attr]
    assert any("finding=P3" in question for question in pr.questions())


def test_the_extra_round_is_given_only_for_an_answer(pr: Pr) -> None:
    pr.challenge(new_finding())
    pr.says("/run-next 1 redesign")
    pr.plan_run()
    pr.challenge()
    pr.challenge()
    assert pr.next_step().step == "plan"
    pr.plan_run()
    pr.challenge()
    assert pr.next_step().step is None


def test_others_first_waits_once_only_the_held_findings_are_left(asked: Pr) -> None:
    asked.says("/run-next 1 others first")
    asked.plan_run()
    assert asked.next_step().step == "plan-challenge"
    asked.challenge()
    move = asked.next_step()
    assert move.step is None and "question on P1, P2" in move.message


def test_the_engineer_can_hold_from_the_container() -> None:
    assert "hold" in PROGRAMS["harness-ledger"][1]


@pytest.mark.parametrize("path", [SPEC, "specs/002-other.md", "docs/product/greeting.md"])
def test_a_drop_run_may_write_specs_and_product_pages(asked: Pr, path: str) -> None:
    seen = context(asked.project, asked.github)
    assert files_opened_for_the_spec(seen, 7) == []
    asked.says("/run-next 1 drop")
    opened = also_writes(asked.project, "engineer", frozenset(files_opened_for_the_spec(seen, 7)))
    call = {"file_path": str(asked.project.root / path), "content": "x"}
    assert decide("engineer", "Write", call, opened).allowed


def test_a_drop_that_leaves_the_spec_alone_is_not_finished(git_repo: Path) -> None:
    def work(pr: Pr) -> None:
        _change(git_repo, PLAN, "\nRead as a list.\n")
        _accept_both(pr, "P1", "P2")

    github, result = _plan_step(git_repo, "1 drop", work)
    assert result == 1
    assert "did not change the spec" in bodies(github)


def test_the_old_spec_approval_is_refused_for_the_right_reason(asked: Pr) -> None:
    asked.says("/run-next 1 drop")
    asked.plan_run()
    said = refusal("tests", asked.github, asked.project)
    assert "a part was dropped since" in said


def test_a_bad_answer_after_a_hold_does_not_bring_the_old_answer_back(asked: Pr) -> None:
    asked.says("/run-next 1 drop")
    seen = context(asked.project, asked.github)
    assert hold_finding(seen, 7, "P2", "Nothing is left to build.", role="engineer").code == 0
    asked.says("/run-next 1 maybe")
    assert files_opened_for_the_spec(seen, 7) == []
    assert asked.finding().part_call.chosen == ""  # type: ignore[union-attr]


def test_two_bad_answers_are_each_replied_to_once(asked: Pr) -> None:
    asked.says("/run-next 1 maybe")
    asked.says("/run-next 1 perhaps")
    assert asked.says("thanks") == ""
    assert asked.says("thanks again") == ""


@pytest.mark.spec080_AC6
def test_the_part_question_gives_the_recommendation_before_the_problem_and_options(
    asked: Pr,
) -> None:
    [question] = asked.questions()
    places = [
        question.index(words)
        for words in (
            "1 answer needed.",
            "Recommended: `drop`",
            "**The problem:** P2 is a second problem",
            "**For example:**",
            "**redesign**",
        )
    ]
    assert places == sorted(places)


@pytest.mark.spec080_AC11
def test_a_part_question_asked_again_keeps_what_accepting_leaves(asked: Pr) -> None:
    """The owner sees the cost of accepting every time the question is shown."""
    assert ask(context(asked.project, asked.github), 7, step="plan", text="[]").code == 0
    again = asked.github.comments(7)[-1].body
    assert "If you accept, this is left as it is" in again
    assert "others first" in again
