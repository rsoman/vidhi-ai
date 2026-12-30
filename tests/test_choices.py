"""A choice shows what each option costs, and a changed choice reaches the spec (spec 076)."""

import json
from pathlib import Path
from typing import Any

import pytest

from tests.conftest import git
from tests.fakes import BOT, with_result
from tests.plan_fakes import (
    APPROVE,
    OWNER,
    PLANNED,
    bodies,
    context,
    plan_pr,
    record,
    refusal,
    step,
)
from tests.test_plan_challenge import ANSWERS, PLAN, PLAN_TEXT, SPEC, _claude
from vidhi.core.github import Issue
from vidhi.core.project import Project, load_project
from vidhi.services.owner_commands import apply_owner_commands
from vidhi.services.pipeline_plan import pr_move
from vidhi.services.questions import ask
from vidhi.services.run_step import ClaudeRun, run_step

POINTS = {"get": "one file", "adds": "a table", "risk": "it grows", "wrong": "if tiny"}
NOT_CHALLENGED = "The options were not challenged. Comment `/run-next` to try again."
NOT_SAID = "The plan does not say which criteria the change affects. Run the step again."
SPEC_TEXT = (
    "# 001\n\n- **Plan review:** needed\n\n## Acceptance criteria\n\n"
    "- **AC1** The user sees a greeting.\n- **AC3** It is kept in a file.\n"
)
PAGE = "docs/product/greeting.md"
TESTED_PLAN = PLAN_TEXT + "- AC3, Promise 1: keeps the greeting.\n"


def option(name: str, **more: Any) -> dict[str, Any]:
    """One option with its four points, changed as asked."""
    full = {"name": name, **POINTS, **more}
    return {key: value for key, value in full.items() if value is not None}


def question(*options: Any, recommended: str = "A file") -> dict[str, Any]:
    """A question of the plan step, a choice when it has options."""
    asked: dict[str, Any] = {
        "question": "Where are results stored?",
        "recommended": recommended,
        "why": "it is simple",
    }
    if options:
        asked["options"] = list(options)
    return asked


CHOICE = question(option("A file"), option("A database"))


def views(*letters: str) -> str:
    """What the lead engineer says of these options of choice 1."""
    return "\n\n".join(f"### Choice 1 option {x}\n\nIt holds, {x}." for x in letters or ("a", "b"))


class Pr:
    """One PR whose plan step asks a choice."""

    def __init__(self, project: Project) -> None:
        self.project = project
        self.github = plan_pr()

    def ask(self, *questions: Any) -> int:
        """The plan step asks these questions."""
        seen = context(self.project, self.github)
        return ask(seen, 7, step="plan", text=json.dumps(questions)).code

    def challenge(self, said: str = "", *, ok: bool = True) -> int:
        """Run the choice challenge, which posts this."""

        def work() -> None:
            if said:
                self.github.create_comment(7, said)

        return step("choice-challenge", self.project, self.github, during=work, ok=ok)

    def says(self, body: str, author: str = OWNER) -> None:
        """Post a comment and apply the owner's commands."""
        self.github.post_as(author, body)
        apply_owner_commands(context(self.project, self.github), pr=7)

    def next_step(self) -> Any:
        """What the pipeline would do now."""
        pr = self.github.pull_request(7)
        seen = context(self.project, self.github)
        return pr_move(seen, Issue(7, (), "open"), pr, fresh=False, tell=False)  # type: ignore[arg-type]


@pytest.fixture
def pr(example_repo: Path) -> Pr:
    """A PR with an approved spec and no question yet."""
    return Pr(load_project(example_repo))


@pytest.fixture
def kept(pr: Pr) -> Pr:
    """A PR on which the plan step asked a choice."""
    assert pr.ask(CHOICE) == 0
    return pr


@pytest.mark.parametrize(
    "key, asked",
    [
        ("get", "what you get"),
        ("adds", "what it adds"),
        ("risk", "what can go wrong"),
        ("wrong", "when"),
    ],
)
def test_an_option_without_a_point_is_refused(pr: Pr, key: str, asked: str) -> None:
    asked_text = json.dumps([question(option("A file"), option("A database", **{key: None}))])
    said = ask(context(pr.project, pr.github), 7, step="plan", text=asked_text)
    assert said.code == 1
    assert f"Option b does not say {asked}" in "\n".join(line.text for line in said.lines)


def test_a_bare_letter_needs_options(pr: Pr) -> None:
    assert pr.ask(question(recommended="Option b")) == 1


def test_a_yes_or_no_question_is_asked_as_before(pr: Pr) -> None:
    assert pr.ask(question(recommended="Yes")) == 0
    assert "Where are results stored?" in bodies(pr.github)
    assert "choice" not in bodies(pr.github).lower()


def test_a_choice_is_not_asked_before_it_is_challenged(kept: Pr) -> None:
    assert "Where are results stored?" not in bodies(kept.github)


@pytest.mark.parametrize("name", ["plan", "plan-challenge", "tests"])
def test_only_the_choice_challenge_runs_while_a_choice_waits(kept: Pr, name: str) -> None:
    assert refusal(name, kept.github, kept.project)
    assert not refusal("choice-challenge", kept.github, kept.project)
    assert kept.next_step().step == "choice-challenge"


def test_no_choice_no_challenge(pr: Pr) -> None:
    assert refusal("choice-challenge", pr.github, pr.project)


def test_the_owner_sees_each_option_with_the_view_of_it(kept: Pr) -> None:
    assert kept.challenge(views()) == 0
    asked = next(c.body for c in kept.github.comments(7) if "a) A file" in c.body)
    for text in ("Where are results stored?", "a) A file", "b) A database", "It holds, b."):
        assert text in asked
    assert asked.count("one file") == 2
    assert not refusal("plan", kept.github, kept.project)


@pytest.mark.parametrize("said, ok", [(views("a"), True), ("", True), (views(), False)])
def test_an_unfinished_challenge_asks_nothing(kept: Pr, said: str, ok: bool) -> None:
    assert kept.challenge(said, ok=ok) == 1
    assert NOT_CHALLENGED in bodies(kept.github)
    assert "a) A file" not in bodies(kept.github)
    assert not refusal("choice-challenge", kept.github, kept.project)


@pytest.mark.parametrize("command", ["/revise-plan\nUse files.", "/run-next use files"])
def test_the_owner_may_replace_a_kept_choice(kept: Pr, command: str) -> None:
    kept.says(command)
    assert not refusal("plan", kept.github, kept.project)


def test_a_bare_run_next_keeps_the_choice(kept: Pr) -> None:
    kept.says("/run-next")
    assert refusal("plan", kept.github, kept.project)


def test_an_answer_owes_a_plan_run(kept: Pr) -> None:
    assert kept.challenge(views()) == 0
    kept.github.post_as(BOT, record("plan", kept.github.head_sha))
    assert kept.next_step().step != "plan"
    kept.says("/run-next 1 a")
    assert kept.next_step().step == "plan"


class Repo:
    """A repository with a spec, its product page and an approved plan."""

    def __init__(self, repo: Path) -> None:
        self.repo = repo
        for name, text in ((SPEC, SPEC_TEXT), (PLAN, TESTED_PLAN), (PAGE, "# Greeting\n")):
            (repo / name).parent.mkdir(parents=True, exist_ok=True)
            (repo / name).write_text(text, encoding="utf-8")
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", "Spec and plan")
        self.project = load_project(repo)
        self.github = plan_pr(PLANNED, (BOT, record("plan-challenge")), (OWNER, APPROVE))
        self.github.contents[SPEC] = SPEC_TEXT

    def says(self, body: str) -> None:
        """Post the owner's comment."""
        self.github.post_as(OWNER, body)

    def change(self, name: str, old: str, new: str) -> None:
        """Change a file, commit it and show it on the PR."""
        path = self.repo / name
        path.write_text(path.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")
        git(self.repo, "commit", "-qam", f"Change {name}")
        self.github.contents[name] = path.read_text(encoding="utf-8")

    def run(self, *changes: tuple[str, str, str], said: str = "", ok: bool = True) -> int:
        """Run the plan step for real; it makes these changes and says this of the criteria."""

        def work() -> None:
            for change in changes:
                self.change(*change)
            text = ANSWERS + (f"\n\n### Criteria affected\n\n{said}" if said else "")
            self.github.create_comment(7, text)

        seen = context(self.project, self.github)
        claude = with_result(self.github, "plan", _claude(work, ok=ok))
        return run_step("plan", 7, seen, ClaudeRun(claude, repo=self.repo)).code


SPEC_CHANGE = (SPEC, "kept in a file", "kept in a database")
PAGE_CHANGE = (PAGE, "# Greeting\n", "# Greeting\n\nKept in a database.\n")
PLAN_CHANGE = (PLAN, "# Plan 001", "# Plan 001, stored in a database")


@pytest.fixture
def revised(git_repo: Path) -> Repo:
    """The owner asked for a revision of an approved plan."""
    repo = Repo(git_repo)
    repo.says("/revise-plan\nUse a database.")
    return repo


def test_a_revision_changes_the_spec_and_names_the_criterion(revised: Repo) -> None:
    assert revised.run(SPEC_CHANGE, PAGE_CHANGE, PLAN_CHANGE, said="AC3") == 0
    assert "may only change plans" not in bodies(revised.github)
    assert "approve the spec and then the plan again" in bodies(revised.github)
    assert refusal("tests", revised.github, revised.project)


def test_both_approvals_are_needed_again(revised: Repo) -> None:
    assert revised.run(SPEC_CHANGE, PAGE_CHANGE, said="AC3") == 0
    revised.says(APPROVE)
    assert refusal("tests", revised.github, revised.project)
    revised.says("/approve-spec")
    assert refusal("tests", revised.github, revised.project)
    revised.says(APPROVE)
    assert not refusal("tests", revised.github, revised.project)


def test_none_leaves_the_spec_approval(revised: Repo) -> None:
    assert revised.run(PLAN_CHANGE, said="none") == 0
    assert "A criterion changed" not in bodies(revised.github)


@pytest.mark.parametrize(
    "changes, said, seen",
    [
        ((PLAN_CHANGE,), "", NOT_SAID),
        ((PLAN_CHANGE,), "Something.", NOT_SAID),
        ((PLAN_CHANGE,), "AC3", "names AC3 as affected but did not change it"),
        ((SPEC_CHANGE, PAGE_CHANGE), "AC1", "changed AC3 and does not name it"),
        ((SPEC_CHANGE, PAGE_CHANGE), "none", "changed AC3 and does not name it"),
        ((SPEC_CHANGE,), "AC3", "no product page"),
        ((PLAN_CHANGE,), "not possible: out of scope.", "not possible"),
    ],
)
def test_what_is_said_must_fit_what_changed(
    revised: Repo, changes: Any, said: str, seen: str
) -> None:
    assert revised.run(*changes, said=said) == 1
    assert seen in bodies(revised.github)


def test_not_possible_changes_nothing_and_says_so(revised: Repo) -> None:
    said = "not possible: this needs the spec's scope changed, so nothing was changed."
    assert revised.run(said=said) == 0
    assert "could not do what" in bodies(revised.github)


def test_without_a_reason_the_spec_may_not_change(git_repo: Path) -> None:
    repo = Repo(git_repo)
    repo.github = plan_pr()
    assert repo.run(SPEC_CHANGE, PLAN_CHANGE, said="AC3") == 1
    assert f"The plan step may only change plans, but it changed {SPEC}." in bodies(repo.github)


def test_a_cut_off_change_can_be_run_again(revised: Repo) -> None:
    assert revised.run(SPEC_CHANGE, ok=False) != 0
    assert "approve the spec and then the plan again" in bodies(revised.github)
    assert not refusal("plan", revised.github, revised.project)
    pr = revised.github.pull_request(7)
    seen = context(revised.project, revised.github)
    move = pr_move(seen, Issue(7, (), "open"), pr, fresh=False, tell=False)  # type: ignore[arg-type]
    assert move.step == "plan"
    assert revised.run(PAGE_CHANGE, said="AC3") == 0
