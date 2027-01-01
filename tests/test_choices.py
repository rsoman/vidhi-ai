"""A choice shows what each option costs, and a changed choice reaches the spec (spec 076)."""

import base64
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
from vidhi.core.github import Comment, Issue
from vidhi.core.parts import choices
from vidhi.core.project import Project, load_project
from vidhi.services.fix_loop import step_prompt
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


def option(name: str | None, **more: Any) -> dict[str, Any]:
    """One option with its four points, changed as asked."""
    full = {"name": name, **POINTS, **more}
    return {key: value for key, value in full.items() if value is not None}


def question(*options: Any, recommended: str = "A file") -> dict[str, Any]:
    """A question of the plan step, a choice when it has options."""
    asked: dict[str, Any] = {
        "question": "Where are results stored?",
        "recommended": recommended,
        "why": "it is simple",
        "problem": "Results are lost today.",
        "example": "A result is gone after a restart.",
    }
    if options:
        asked["options"] = list(options)
    else:
        asked["choices"] = [
            {"answer": answer, "get": "one thing", "cost": "another"}
            for answer in dict.fromkeys((recommended, "no"))
        ]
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
    asked = question(recommended="b")
    asked["choices"] = [{"answer": a, "get": "it", "cost": "that"} for a in ("yes", "no")]
    assert pr.ask(asked) == 1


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


@pytest.mark.parametrize("command", ["/run-next use files"])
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


class Run(Repo):
    """A repository where the plan step itself asks."""

    def asking(self, *asked: Any, changes: tuple[tuple[str, str, str], ...] = ()) -> int:
        """Run the plan step, which makes these changes and asks these questions."""

        def work() -> None:
            for change in changes:
                self.change(*change)
            seen = context(self.project, self.github)
            for one in asked:
                ask(seen, 7, step="plan", text=json.dumps(one))

        seen = context(self.project, self.github)
        claude = with_result(self.github, "plan", _claude(work))
        return run_step("plan", 7, seen, ClaudeRun(claude, repo=self.repo)).code

    def challenge(self, said: str) -> int:
        """Run the choice challenge, which posts this."""

        def work() -> None:
            self.github.create_comment(7, said)

        return step("choice-challenge", self.project, self.github, during=work)

    def answers(self, body: str) -> None:
        """Post the owner's comment and apply their commands."""
        self.says(body)
        apply_owner_commands(context(self.project, self.github), pr=7)

    def move(self) -> Any:
        """What the pipeline would do now."""
        pr = self.github.pull_request(7)
        seen = context(self.project, self.github)
        return pr_move(seen, Issue(7, (), "open"), pr, fresh=False, tell=False)  # type: ignore[arg-type]


@pytest.fixture
def first(git_repo: Path) -> Run:
    """A PR with an approved spec and no plan run yet."""
    run = Run(git_repo)
    run.github = plan_pr()
    run.github.contents[SPEC] = SPEC_TEXT
    return run


@pytest.fixture
def approved(git_repo: Path) -> Run:
    """A PR with an approved plan."""
    return Run(git_repo)


def test_a_run_that_only_asks_is_no_plan(first: Run) -> None:
    assert first.asking([CHOICE]) == 0
    assert first.move().step == "choice-challenge"
    assert first.challenge(views()) == 0
    assert refusal("plan-challenge", first.github, first.project)
    assert refusal("tests", first.github, first.project)
    first.answers("/run-next 1 a")
    assert first.move().step == "plan"


@pytest.mark.parametrize("answer", ["/run-next a", "/run-next go with the file"])
def test_an_answer_in_words_runs_the_plan_step(first: Run, answer: str) -> None:
    assert first.asking([CHOICE]) == 0
    assert first.challenge(views()) == 0
    first.answers(answer)
    assert first.move().step == "plan"


def test_replacing_a_kept_choice_runs_the_plan_step(first: Run) -> None:
    assert first.asking([CHOICE]) == 0
    first.answers("/run-next use files")
    assert first.move().step == "plan"


def test_answering_another_question_keeps_the_choice(first: Run) -> None:
    assert first.asking([question(recommended="Yes"), CHOICE]) == 0
    first.answers("/run-next 1 yes")
    assert first.move().step == "choice-challenge"


def test_two_calls_give_one_list_of_choices(first: Run) -> None:
    other = {**CHOICE, "question": "Which format?"}
    assert first.asking([CHOICE], [other]) == 0
    both = views() + "\n\n### Choice 2 option a\n\nOk.\n\n### Choice 2 option b\n\nOk."
    last = [c.body for c in first.github.comments(7) if "harness-choices v1" in c.body][-1]
    data = last.split("data=")[1].split()[0]
    assert len(json.loads(base64.urlsafe_b64decode(data))) == 2
    assert first.challenge(both) == 0


def test_a_heading_may_name_the_option(first: Run) -> None:
    assert first.asking([CHOICE]) == 0
    said = views().replace("option a", "option a: A file")
    assert first.challenge(said) == 0


def test_an_asked_again_choice_keeps_its_points(pr: Pr) -> None:
    assert pr.ask(CHOICE) == 0
    assert pr.challenge(views()) == 0
    assert pr.ask(question(recommended="Yes")) == 0
    again = pr.github.comments(7)[-1].body
    assert "a) A file" in again and "It holds, a." in again


def test_a_choice_waiting_for_an_answer_blocks_approval_and_tests(approved: Run) -> None:
    approved.answers("/revise-plan\nLook at storage.")
    assert approved.asking([CHOICE]) == 0
    assert approved.challenge(views()) == 0
    approved.answers(APPROVE)
    assert refusal("tests", approved.github, approved.project)


@pytest.mark.parametrize(
    "options",
    [
        ["A file", "A database"],
        {"a": "A file"},
        [option("A file")],
        [option("A file"), option(None)],
    ],
)
def test_options_must_be_two_or_more_named_objects(pr: Pr, options: Any) -> None:
    asked = {**question(), "options": options}
    assert pr.ask(asked) == 1
    assert "Where are results stored?" not in bodies(pr.github)


@pytest.mark.parametrize("said", ["`none`", "**none**", "none: AC3 already says this."])
def test_none_may_be_written_in_these_ways(revised: Repo, said: str) -> None:
    assert revised.run(PLAN_CHANGE, said=said) == 0


def test_a_restored_criterion_still_asks_for_the_spec(revised: Repo) -> None:
    assert revised.run(SPEC_CHANGE, ok=False) != 0
    back = (SPEC, "kept in a database", "kept in a file")
    assert revised.run(back, PLAN_CHANGE, said="none") == 0
    assert "/approve-spec" in refusal("tests", revised.github, revised.project)
    pr = revised.github.pull_request(7)
    seen = context(revised.project, revised.github)
    move = pr_move(seen, Issue(7, (), "open"), pr, fresh=False, tell=False)  # type: ignore[arg-type]
    assert "/approve-spec" in str(move)
    revised.says("/approve-spec")
    revised.says(APPROVE)
    assert not refusal("tests", revised.github, revised.project)


def test_not_possible_waits_for_the_owner(revised: Repo) -> None:
    assert revised.run(said="not possible: this needs the spec's scope changed.") == 0
    assert "ai:needs-human" in revised.github.labels


def test_not_possible_must_say_what_is_needed(revised: Repo) -> None:
    assert revised.run(said="not possible") == 1


def test_not_possible_needs_no_plan(first: Run) -> None:
    assert first.asking([CHOICE]) == 0
    assert first.challenge(views()) == 0
    first.answers("/run-next 1 a")
    (first.repo / PLAN).unlink()
    git(first.repo, "commit", "-qam", "No plan yet")
    first.github.files = [SPEC]
    assert first.run(said="not possible: the spec rules this out.") == 0
    assert "ai:needs-human" in first.github.labels


def test_the_plan_step_may_not_change_whether_review_is_needed(revised: Repo) -> None:
    drop_review = (SPEC, "**Plan review:** needed", "**Plan review:** not needed")
    assert revised.run(drop_review, SPEC_CHANGE, PAGE_CHANGE, said="AC3") == 1


def test_a_run_that_asks_may_only_change_plans(approved: Run) -> None:
    approved.answers("/revise-plan\nLook at storage.")
    assert approved.asking([CHOICE], changes=(PAGE_CHANGE,)) == 1
    assert "may only change plans" in bodies(approved.github)


def test_words_with_no_open_question_owe_no_plan_run(approved: Run) -> None:
    approved.answers("/run-next 3 retries please")
    assert approved.move().step != "plan"


@pytest.mark.parametrize(
    "skill", ["skills/plan/SKILL.md", "skills/plan-challenge/SKILL.md", "templates/plan.md"]
)
def test_the_four_points_are_asked_of_each_approach(skill: str) -> None:
    text = " ".join((Path(__file__).parent.parent / skill).read_text(encoding="utf-8").split())
    for words in ("what you get", "what it adds", "what can go wrong", "would be wrong"):
        assert words in text


def test_not_possible_is_said_once(revised: Repo) -> None:
    assert revised.run(said="not possible: this needs the spec's scope changed.") == 0
    revised.github.labels.remove("ai:needs-human")
    assert revised.run(PLAN_CHANGE) == 0
    assert "ai:needs-human" not in revised.github.labels
    assert bodies(revised.github).count("The change could not be made") == 1


def test_after_not_possible_with_no_plan_a_plan_can_be_written(first: Run) -> None:
    (first.repo / PLAN).unlink()
    git(first.repo, "commit", "-qam", "No plan yet")
    first.github.files = [SPEC]
    assert first.asking([CHOICE]) == 0
    assert first.challenge(views()) == 0
    first.answers("/run-next 1 a")
    assert first.run(said="not possible: the spec rules this out.") == 0
    assert "`/revise-plan`" not in first.github.comments(7)[-1].body
    first.answers("/run-next do it with a file")
    (first.repo / PLAN).write_text(TESTED_PLAN, encoding="utf-8")
    git(first.repo, "add", "-A")
    git(first.repo, "commit", "-qm", "The plan")
    first.github.files = [SPEC, PLAN]
    first.github.contents[PLAN] = TESTED_PLAN
    assert first.run(said="none") == 0


def test_an_open_choice_stops_the_approval_and_the_pipeline(approved: Run) -> None:
    ask(context(approved.project, approved.github), 7, step="plan", text=json.dumps([CHOICE]))
    assert approved.challenge(views()) == 0
    approved.says(APPROVE)
    assert refusal("tests", approved.github, approved.project)
    approved.github.labels.clear()
    move = approved.move()
    assert move.step is None
    assert "choice" in str(move)


@pytest.mark.parametrize("said", ["AC3 (AC1 is not affected)", "AC3, see below."])
def test_the_named_criteria_may_be_explained(revised: Repo, said: str) -> None:
    assert revised.run(SPEC_CHANGE, PAGE_CHANGE, said=said) == 0


def test_the_statement_may_be_on_the_heading_line(revised: Repo) -> None:
    def work() -> None:
        revised.change(*PLAN_CHANGE)
        revised.github.create_comment(7, ANSWERS + "\n\n### Criteria affected: none")

    seen = context(revised.project, revised.github)
    claude = with_result(revised.github, "plan", _claude(work))
    assert run_step("plan", 7, seen, ClaudeRun(claude, repo=revised.repo)).code == 0


def test_an_answer_is_used_once(first: Run) -> None:
    assert first.asking([CHOICE]) == 0
    assert first.challenge(views()) == 0
    first.answers("/run-next 1 a")
    other = {**CHOICE, "question": "Which format?"}
    assert first.asking([other]) == 0
    assert first.challenge(views().replace("Choice 1", "Choice 1")) == 0
    first.github.labels.clear()
    assert first.move().step != "plan"


def test_a_wordy_answer_to_another_question_keeps_the_choice(first: Run) -> None:
    assert first.asking([question(recommended="Yes"), CHOICE]) == 0
    first.answers("/run-next yes")
    assert first.move().step == "choice-challenge"


def test_revise_plan_keeps_a_choice_asked_before_any_plan(first: Run) -> None:
    assert first.asking([CHOICE]) == 0
    first.answers("/revise-plan\nUse files.")
    assert first.move().step == "choice-challenge"


def test_revise_plan_replaces_a_kept_choice_once_there_is_a_plan(approved: Run) -> None:
    ask(context(approved.project, approved.github), 7, step="plan", text=json.dumps([CHOICE]))
    approved.answers("/revise-plan\nUse files.")
    assert not refusal("plan", approved.github, approved.project)


def test_words_replace_a_choice_that_failed_its_challenge(first: Run) -> None:
    assert first.asking([question(recommended="Yes"), CHOICE]) == 0
    first.challenge("nothing to say")
    first.answers("/run-next drop the database idea, use files")
    assert not refusal("plan", first.github, first.project)


def test_the_stop_names_no_fixed_number(first: Run) -> None:
    assert first.asking([CHOICE]) == 0
    assert first.challenge(views()) == 0
    move = first.move()
    assert "`/run-next`, its number and a letter" in str(move)


def test_a_reason_may_be_below_not_possible(revised: Repo) -> None:
    def work() -> None:
        text = ANSWERS + "\n\n### Criteria affected: not possible:\n\nThe scope would change."
        revised.github.create_comment(7, text)

    seen = context(revised.project, revised.github)
    claude = with_result(revised.github, "plan", _claude(work))
    assert run_step("plan", 7, seen, ClaudeRun(claude, repo=revised.repo)).code == 0


def test_a_run_that_asked_has_read_the_part_answer() -> None:
    asked = [
        Comment(
            1,
            "<!-- harness-part-answer v1 project=ex comment=1 question=1 finding=P2 "
            "option=redesign -->",
            BOT,
        ),
        Comment(2, record("plan", outcome="asked").replace("project=example", "project=ex"), BOT),
    ]
    assert choices(asked[:1], project="ex", trusted=frozenset({BOT})).due
    assert not choices(asked, project="ex", trusted=frozenset({BOT})).due


def test_the_challenge_is_handed_the_choices_in_plain_words(kept: Pr) -> None:
    seen = context(kept.project, kept.github)
    prompt = step_prompt("choice-challenge", 7, seen, (), kept.github.comments(7))
    for text in ("Choice 1: Where are results stored?", "### Choice 1 option b", "A database"):
        assert text in prompt
    assert "what can go wrong: it grows" in prompt.lower()


@pytest.mark.spec080_AC6
def test_a_challenged_choice_shows_the_problem_before_its_options(kept: Pr) -> None:
    assert kept.challenge(views()) == 0
    body = next(c.body for c in kept.github.comments(7) if "a) A file" in c.body)
    places = [
        body.index(words)
        for words in (
            "Recommended: `A file`",
            "**The problem:** Results are lost today.",
            "**a) A file**",
            "It holds, a.",
        )
    ]
    assert places == sorted(places)
