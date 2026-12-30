"""The engineer checks a revised plan before pushing it: the steps of plan_self_check.feature."""

from pathlib import Path

from pytest_bdd import given, parsers, scenarios, then, when

from tests.conftest import git
from tests.fakes import FakeGitHub, with_result
from tests.test_plan_challenge import (
    CHALLENGED,
    PLAN,
    PLAN_TEXT,
    PLANNED,
    SPEC,
    SPEC_TEXT,
    _claude,
    _context,
    _github,
)
from tests.test_plan_standing import plan_finding
from vidhi.core.context import PrContext
from vidhi.core.project import load_project
from vidhi.services.owner_commands import FindingMove, move_finding
from vidhi.services.run_step import ClaudeRun, run_step

ROOT = Path(__file__).resolve().parent.parent
scenarios("plan_self_check.feature")


class Plans:
    """A repository and its PR, on which plan runs are made."""

    def __init__(self, repo: Path) -> None:
        for name, text in ((SPEC, SPEC_TEXT), (PLAN, PLAN_TEXT)):
            (repo / name).parent.mkdir(parents=True, exist_ok=True)
            (repo / name).write_text(text, encoding="utf-8")
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", "Spec and plan")
        self.repo, self.code, self.runs = repo, 0, 0
        findings = (plan_finding("P1"), plan_finding("P2"))
        self.github: FakeGitHub = _github(PLANNED, CHALLENGED, findings=findings)

    def run(
        self,
        *,
        status: str = "",
        checked: tuple[str, ...] = (),
        uses: bool = True,
        change: bool = True,
    ) -> None:
        """One plan run: answer both findings, change the plan and post a self-check."""
        context = _context(load_project(self.repo), self.github)
        self.runs += 1

        def work() -> None:
            if change:
                self._change()
            for name in ("P1", "P2") if status else ():
                self._answer(context, name, status)
            if checked:
                self.github.create_comment(7, _self_check(checked, uses=uses))

        claude = with_result(self.github, "plan", _claude(work))
        self.code = run_step("plan", 7, context, ClaudeRun(claude, repo=self.repo)).code

    def _change(self) -> None:
        """Commit a change to the plan."""
        with (self.repo / PLAN).open("a", encoding="utf-8") as plan:
            plan.write(f"\nChange {self.runs}.\n")
        git(self.repo, "commit", "-qam", "Revise the plan")

    def _answer(self, context: PrContext[FakeGitHub], name: str, status: str) -> None:
        """Answer a finding as the engineer."""
        move = FindingMove(name, status, "see the plan")
        assert move_finding(context, move, pr=7, role="engineer").code == 0

    def said(self) -> str:
        """Every comment on the PR as one text."""
        return "\n".join(comment.body for comment in self.github.comments(7))


def _self_check(ids: tuple[str, ...], *, uses: bool) -> str:
    """A self-check comment with a heading per finding."""
    text = "## Self-check\n\n"
    if uses:
        text += "### What else uses this\n\nThe list of steps.\n\n"
    return text + "".join(f"### {name}\n\nTried a quoted line: it holds.\n\n" for name in ids)


def _ids(words: str) -> tuple[str, ...]:
    """The finding ids named in a step, none for "nothing"."""
    return () if words == "nothing" else tuple(words.split(" and "))


@given(
    "a PR with a plan the lead engineer challenged, with the findings P1 and P2",
    target_fixture="plans",
)
def pr_with_findings(git_repo: Path) -> Plans:
    return Plans(git_repo)


@when(parsers.re(r"the plan step handles P1 and P2 and checks (?P<words>.+)"))
def handles(plans: Plans, words: str) -> None:
    plans.run(status="accepted", checked=_ids(words))


@when("the plan step handles P1 and P2 and lists no other use")
def no_use(plans: Plans) -> None:
    plans.run(status="accepted", checked=("P1", "P2"), uses=False)


@when("the plan step rejects P1 and P2 and changes the plan")
def rejects(plans: Plans) -> None:
    plans.run(status="disputed")


@given("a plan run that handled P1 and P2 with no self-check")
def unchecked_run(plans: Plans) -> None:
    plans.run(status="accepted")


@given("a finished plan run that handled and checked P1 and P2")
def checked_run(plans: Plans) -> None:
    plans.run(status="accepted", checked=("P1", "P2"))
    assert plans.code == 0


@when(parsers.re(r"the next plan run changes nothing and checks (?P<words>.+)"))
def next_unchanged(plans: Plans, words: str) -> None:
    plans.run(change=False, checked=_ids(words))


@when("the next plan run changes the plan and checks nothing")
def next_changed(plans: Plans) -> None:
    plans.run()


@then("the plan step finishes")
def finishes(plans: Plans) -> None:
    assert plans.code == 0, plans.said()


@then(parsers.parse('the plan step does not finish and the PR says "{text}"'))
def does_not_finish(plans: Plans, text: str) -> None:
    assert plans.code == 1
    assert text in plans.said()


def test_the_engineer_is_told_to_check_a_revised_plan() -> None:
    text = (ROOT / "skills" / "plan" / "SKILL.md").read_text(encoding="utf-8")
    for words in ("## Self-check", "### What else uses this", "other forms"):
        assert words in text
