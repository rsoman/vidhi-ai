"""A plan starts with a page the owner approves from, then a sheet for the builder."""

import json
from pathlib import Path

import pytest

from tests.conftest import git, plan_opening
from tests.fakes import BOT, FakeGitHub
from tests.test_document_parts import _run_plan, _said, _start, _tests_refusal
from tests.test_plan_review import (
    APPROVE,
    APPROVERS,
    OWNER,
    PLAN,
    PLAN_TEXT,
    TRUSTED,
    _challenge,
    _claude,
    _record,
)
from vidhi.core.choices import open_plan_questions
from vidhi.core.context import PrContext
from vidhi.core.document_parts import page_words, plan_problems
from vidhi.core.guard import decide
from vidhi.core.pipeline import PrState, next_move
from vidhi.core.project import load_project
from vidhi.core.question_layout import Post, comment, strike_out
from vidhi.core.questions import new_questions
from vidhi.services.run_step import ClaudeRun, run_step

ROOT = Path(__file__).resolve().parents[1]
PAGE = ("The problem", "How it will work", "What you see, risk and pay", "Choices", "Not tried")
SHEET = (
    "How it works",
    "Approaches",
    "The choice",
    "Design",
    "What could break it",
    "Reuse",
    "Walkthrough of one case",
    "Rules applied",
    "Parts",
    "Promises",
    "Changes",
    "Tests",
)
SMALL_SHEET = ("The choice", "Reuse", "Promises", "Changes", "Tests")


def a_plan(
    page: tuple[str, ...] = PAGE,
    sheet: tuple[str, ...] = SHEET,
    texts: dict[str, str] | None = None,
) -> str:
    """A plan with these headings, each holding its text or two words."""
    said = texts or {}
    first = "".join(f"### {name}\n\n{said.get(name, 'Some words.')}\n\n" for name in page)
    rest = "".join(f"## {name}\n\n{said.get(name, 'Some words.')}\n\n" for name in sheet)
    return f"# Plan 001\n\n## For the owner\n\n{first}## Build sheet\n\n{rest}"


def page_of(words: int, extra: str = "") -> str:
    """A plan whose owner's page has exactly this many words."""
    filler = words - page_words(a_plan(texts={"Choices": "."}))
    return a_plan(texts={"Choices": ". " + "word " * filler + extra})


@pytest.mark.spec081_AC1
def test_a_complete_plan_passes() -> None:
    assert plan_problems(a_plan(), small=False) == []


@pytest.mark.spec081_AC1
@pytest.mark.parametrize("name", PAGE + SHEET)
def test_each_heading_left_out_is_named(name: str) -> None:
    text = a_plan(tuple(n for n in PAGE if n != name), tuple(n for n in SHEET if n != name))
    assert plan_problems(text, small=False) == [f"Missing: {name}"]


@pytest.mark.spec081_AC1
def test_the_two_parts_are_needed_by_name() -> None:
    text = a_plan().replace("## Build sheet\n\n", "")
    assert plan_problems(text, small=False) == ["Missing: Build sheet"]


@pytest.mark.spec081_AC1
def test_headings_are_in_order_and_nothing_else_comes_first() -> None:
    swapped = (PAGE[1], PAGE[0], *PAGE[2:])
    assert plan_problems(a_plan(swapped), small=False) == ['"The problem" is out of order']
    early = (SHEET[0], "Contract", *SHEET[1:])
    assert plan_problems(a_plan(sheet=early), small=False) == [
        '"Contract" comes before the build detail is over'
    ]
    assert plan_problems(a_plan() + "## Checks\n\nC1.\n", small=False) == []


@pytest.mark.spec081_AC1
def test_the_shipped_templates_have_the_new_shape() -> None:
    for path in ("templates/plan.md", "docs/plans/_template.md"):
        text = (ROOT / path).read_text("utf-8")
        assert plan_problems(text, small=False) == []


@pytest.mark.spec081_AC2
def test_400_words_pass_and_401_do_not() -> None:
    assert page_words(page_of(400)) == 400
    assert plan_problems(page_of(400), small=False) == []
    assert plan_problems(page_of(401), small=False) == [
        "The owner's page has 401 words and the limit is 400"
    ]


@pytest.mark.spec081_AC2
def test_the_risk_list_and_hidden_lines_are_not_counted() -> None:
    risks = "\n\n<!-- a note -->\n\n## Accepted risks\n\n- P1: " + "harm " * 50
    text = page_of(400, extra=risks)
    assert plan_problems(text, small=False) == []


@pytest.mark.spec081_AC10
def test_a_heading_with_nothing_under_it_is_missing() -> None:
    text = a_plan(sheet=tuple(n for n in SHEET if n != "Reuse"), texts={"Parts": ""})
    assert plan_problems(text, small=False) == ["Missing: Reuse, Parts"]


@pytest.mark.spec081_AC2
def test_a_long_page_alone_says_to_shorten_it(git_repo: Path) -> None:
    github = _start(git_repo)
    long = PLAN_TEXT.replace("### Choices\n\nSome words.", "### Choices\n\n" + "word " * 500)
    assert _run_plan(git_repo, github, long) == 1
    words = page_words(long)
    notice = f"The plan does not count. The owner's page has {words} words and the limit is 400."
    assert f"{notice} Shorten it and comment `/run-next`." in _said(github)


@pytest.mark.spec081_AC10
def test_every_gap_and_the_length_come_in_one_message(git_repo: Path) -> None:
    github = _start(git_repo)
    bad = PLAN_TEXT.replace("## Reuse\n\nSome words.\n\n", "")
    bad = bad.replace("## Parts\n\nSome words.", "## Parts\n")
    bad = bad.replace("### Choices\n\nSome words.", "### Choices\n\n" + "word " * 500)
    assert _run_plan(git_repo, github, bad) == 1
    notice = (
        "The plan does not count. Missing: Reuse, Parts. The owner's page has "
        f"{page_words(bad)} words and the limit is 400. Fix all and comment `/run-next`."
    )
    assert notice in _said(github)


@pytest.mark.spec081_AC3
def test_an_open_question_is_asked_for_before_the_approval() -> None:
    state = PrState(
        spec_approved=True,
        head="h",
        plan_posted=True,
        plan_challenged=True,
        plan_questions=(2,),
    )
    move = next_move(state)
    assert move is not None and move.stop is not None
    assert "`/run-next`" in move.stop.actions[0]
    assert "/approve-plan" not in str(move.stop)


@pytest.mark.spec081_AC3
def test_the_tests_step_names_the_open_question(git_repo: Path) -> None:
    github = _start(git_repo)
    assert _run_plan(git_repo, github, PLAN_TEXT) == 0
    github.create_comment(7, _challenge())
    _ask(github)
    refusal = _tests_refusal(git_repo, github)
    assert refusal is not None and refusal.startswith("Question 1 is still open")


@pytest.mark.spec081_AC1
def test_closing_hashes_and_code_blocks_are_read_as_elsewhere() -> None:
    text = a_plan().replace("## For the owner", "## For the owner ##")
    text = text.replace("## Build sheet", "## Build sheet ##")
    assert plan_problems(text, small=False) == []
    fenced = "```\n## Build sheet\n```\n\n" + "word " * 600
    long = a_plan(texts={"Not tried": fenced})
    assert page_words(long) > 600


@pytest.mark.spec081_AC2
def test_only_the_risk_lines_are_left_out_of_the_count() -> None:
    risks = "\n\n## Accepted risks\n\n- P1: harm\n\n" + "word " * 600
    assert page_words(page_of(100, extra=risks)) > 600


@pytest.mark.spec081_AC10
def test_run_next_writes_a_refused_plan_again() -> None:
    state = PrState(spec_approved=True, head="h", plan_posted=True, plan_incomplete=True)
    move = next_move(state)
    assert move is not None and move.step == "plan"


@pytest.mark.spec081_AC11
def test_a_small_plan_needs_the_page_and_five_headings() -> None:
    assert plan_problems(a_plan(sheet=SMALL_SHEET), small=True) == []
    assert plan_problems(a_plan(), small=True) == []
    for name in SMALL_SHEET:
        text = a_plan(sheet=tuple(n for n in SMALL_SHEET if n != name))
        assert plan_problems(text, small=True) == [f"Missing: {name}"]


def _ask(github: FakeGitHub, question: str = "Which database?") -> str:
    """The plan step's question on the PR, as the harness posts it."""
    items = [
        {
            "question": question,
            "recommended": "a",
            "problem": "The export needs a store.",
            "example": "A year of lessons.",
            "choices": [
                {"answer": "a", "get": "a file", "cost": "no search"},
                {"answer": "b", "get": "a server", "cost": "a bill"},
            ],
        }
    ]
    asked, _ = new_questions(json.dumps(items), designs=False)
    body = comment(list(asked), Post("plan", "example", "#7", new=1))
    github.post_as(BOT, body)
    return body


@pytest.mark.spec081_AC3
def test_no_approval_counts_while_a_plan_question_is_open(git_repo: Path) -> None:
    github = _start(git_repo)
    assert _run_plan(git_repo, github, PLAN_TEXT) == 0
    github.create_comment(7, _challenge())
    asked = _ask(github)
    asked_id = github.stored[-1].id
    github.post_as(OWNER, APPROVE)
    assert _tests_refusal(git_repo, github) is not None
    context = PrContext(load_project(git_repo), github, APPROVERS, TRUSTED)
    run_step("tests", 7, context, ClaudeRun(_claude(), repo=git_repo))
    assert (
        "This approval does not count: question 1 is still open. Answer it with `/run-next`, "
        "then approve again."
    ) in _said(github)
    github.update_comment(asked_id, strike_out(asked, [1]))
    github.post_as(OWNER, APPROVE)
    assert _tests_refusal(git_repo, github) is None


@pytest.mark.spec081_AC3
def test_a_question_about_a_part_is_not_counted_twice() -> None:
    github = FakeGitHub()
    body = _ask(github) + "\n<!-- harness-part v1 project=example question=1 finding=P2 -->"
    github.update_comment(github.stored[-1].id, body)
    # A later ask shows the part's question again, without its mark.
    _ask(github)
    assert open_plan_questions(github.comments(7), project="example", trusted=TRUSTED) == ()


@pytest.mark.spec081_AC13
@pytest.mark.spec082_AC15
def test_an_old_approved_plan_needs_no_new_page(git_repo: Path) -> None:
    github = _start(git_repo)
    (git_repo / PLAN).parent.mkdir(parents=True, exist_ok=True)
    (git_repo / PLAN).write_text("# Plan\n\n## The problem\n\nOld shape.\n", encoding="utf-8")
    git(git_repo, "add", "docs")
    git(git_repo, "commit", "-qm", "An old plan")
    github.head_sha = git(git_repo, "rev-parse", "HEAD")
    for body in (_record(), _challenge()):
        github.create_comment(7, body)
    github.post_as(OWNER, APPROVE)
    assert _tests_refusal(git_repo, github) is None


@pytest.mark.spec081_AC8
def test_an_engineer_can_try_code_only_outside_the_repository(git_repo: Path) -> None:
    project = load_project(git_repo)
    tried = decide("engineer", "Bash", {"command": "python3 /tmp/trial/try.py"}, project)
    kept = decide("engineer", "Write", {"file_path": str(git_repo / "try.py")}, project)
    assert tried.allowed
    assert not kept.allowed


def _folded(path: str) -> str:
    """A file's words on one line."""
    return " ".join((ROOT / path).read_text("utf-8").split())


@pytest.mark.parametrize(
    ("path", "phrases"),
    [
        pytest.param(
            "skills/plan/SKILL.md",
            ['"For the owner"', '"Build sheet"', "at most 400 words"],
            marks=pytest.mark.spec081_AC1,
        ),
        pytest.param(
            "skills/plan/SKILL.md",
            ["Ask a costly choice as a numbered question before the plan is finished"],
            marks=pytest.mark.spec081_AC3,
        ),
        pytest.param(
            "skills/plan-challenge/SKILL.md",
            ["blocking finding for a costly choice the plan makes without having asked it"],
            marks=pytest.mark.spec081_AC4,
        ),
        pytest.param(
            "skills/plan/SKILL.md",
            ["why the existing one is not used", "one real example and one failure"],
            marks=[pytest.mark.spec081_AC5, pytest.mark.spec081_AC6],
        ),
        pytest.param(
            "skills/plan/SKILL.md",
            ["one job, what it must not do, what it passes on"],
            marks=pytest.mark.spec081_AC7,
        ),
        pytest.param(
            "skills/plan/SKILL.md",
            ["no password, costs nothing and changes nothing elsewhere", "no trial code"],
            marks=pytest.mark.spec081_AC8,
        ),
        pytest.param(
            "skills/plan/SKILL.md",
            ['list it under "Not tried" with what happens if it is wrong'],
            marks=pytest.mark.spec081_AC9,
        ),
        pytest.param(
            "rules/hand-run.md",
            ["For the owner", "Build sheet", "400 words", "Reuse", "Not tried", "costly choice"],
            marks=pytest.mark.spec081_AC12,
        ),
    ],
)
def test_the_rules_for_a_plan_are_written_where_they_are_read(
    path: str, phrases: list[str]
) -> None:
    text = _folded(path)
    for phrase in phrases:
        assert phrase in text


def test_the_fixture_plan_is_complete() -> None:
    tail = "## Promises\n\nA.\n\n## Changes\n\nB.\n\n## Tests\n\nC.\n"
    assert plan_problems(plan_opening() + tail, small=False) == []
