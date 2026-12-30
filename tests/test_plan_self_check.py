"""The engineer checks a revised plan before pushing it: the steps of plan_self_check.feature."""

from pathlib import Path

from pytest_bdd import given, parsers, scenarios, then, when

from tests.conftest import git
from tests.fakes import FakeGitHub, with_result
from tests.test_plan_challenge import (
    CHALLENGED,
    OWNER,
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
from vidhi.services.owner_commands import FindingMove, apply_owner_commands, move_finding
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
        self.before = 0
        findings = (plan_finding("P1"), plan_finding("P2"))
        self.github: FakeGitHub = _github(PLANNED, CHALLENGED, findings=findings)

    def run(
        self,
        *,
        status: str = "",
        answers: dict[str, str] | None = None,
        checked: tuple[str, ...] = (),
        uses: bool = True,
        change: bool = True,
        listing: str = "",
        stray: bool = False,
    ) -> None:
        """One plan run: answer the findings, change the plan and post a self-check."""
        context = self.context()
        self.runs += 1
        self.before = len(self.github.comments(7))
        # The run record has to name a commit that exists, so a later run can compare with it.
        self.github.head_sha = git(self.repo, "rev-parse", "HEAD")
        given = answers or ({"P1": status, "P2": status} if status else {})

        def work() -> None:
            if change:
                self._change(listing)
            for name, answer in given.items():
                self._answer(context, name, answer)
            if checked:
                self.github.create_comment(7, _self_check(checked, uses=uses))
            if stray:
                (self.repo / "stray.py").write_text("x = 1\n", encoding="utf-8")
                git(self.repo, "add", "-A")
                git(self.repo, "commit", "-qm", "Change the code")

        claude = with_result(self.github, "plan", _claude(work))
        self.code = run_step("plan", 7, context, ClaudeRun(claude, repo=self.repo)).code

    def context(self) -> PrContext[FakeGitHub]:
        """The harness's view of the PR."""
        return _context(load_project(self.repo), self.github)

    def _change(self, listing: str) -> None:
        """Commit a change to the plan."""
        with (self.repo / PLAN).open("a", encoding="utf-8") as plan:
            plan.write(f"\nChange {self.runs}.\n{listing}")
        git(self.repo, "commit", "-qam", "Revise the plan")

    def _answer(self, context: PrContext[FakeGitHub], name: str, status: str) -> None:
        """Answer a finding as the engineer."""
        move = FindingMove(name, status, "see the plan", harm="one figure is wrong")
        assert move_finding(context, move, pr=7, role="engineer").code == 0

    def said(self) -> str:
        """What was said on the PR during the last run."""
        return "\n".join(comment.body for comment in self.github.comments(7)[self.before :])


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
    assert plans.code == 1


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
    # Nothing may tell the engineer to push before the self-check.
    assert "revise the plan, push" not in text


@given("a finished plan run that rejected P1 and P2")
def rejected_run(plans: Plans) -> None:
    plans.run(status="disputed")
    assert plans.code == 0


@given("the lead engineer challenged the plan again")
def challenged_again(plans: Plans) -> None:
    plans.github.post_as(*CHALLENGED)


@given("the approver upheld P1")
def upheld(plans: Plans) -> None:
    plans.github.post_as(OWNER, "/uphold P1")
    apply_owner_commands(plans.context(), pr=7)


@when("the plan step accepts P1, rejects P2 and checks P1")
def mixed(plans: Plans) -> None:
    plans.run(answers={"P1": "accepted", "P2": "disputed"}, checked=("P1",))


@when("the plan step offers P1 and P2 as risks and lists them")
def offers(plans: Plans) -> None:
    lines = "".join(f"- {name}: one figure is wrong\n" for name in ("P1", "P2"))
    plans.run(
        answers={"P1": "proposed", "P2": "proposed"}, listing=f"\n## Accepted risks\n\n{lines}"
    )


@given("someone outside the team posted a self-check for P1 and P2")
def stranger_check(plans: Plans) -> None:
    plans.github.post_as("a-stranger", _self_check(("P1", "P2"), uses=True))


@given("a plan run that checked P1 and P2 and also changed the code")
def stray_run(plans: Plans) -> None:
    plans.run(status="accepted", checked=("P1", "P2"), stray=True)
    assert plans.code == 1
