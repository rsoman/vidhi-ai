"""Questions that can be answered with nothing else read, and the spec step's rules ."""

import io
import json
import re
from pathlib import Path

import pytest

from tests.conftest import write_settings
from tests.fakes import BOT
from tests.test_pipeline import OWNER, Hub
from tests.test_team_github import Pulls, checkout  # noqa: F401
from vidhi.cli.hook import run_event
from vidhi.core.context import PrContext
from vidhi.core.github import Comment
from vidhi.core.project import load_project
from vidhi.core.question_counts import question_counts
from vidhi.core.question_record import open_questions
from vidhi.services import team_github
from vidhi.services.questions import answered, ask

ISSUE = 1
ROOT = Path(__file__).resolve().parents[1]
LIMIT = {
    "question": "How many reports can be exported at once?",
    "recommended": "a",
    "why": "it fits one file",
    "problem": "An export has no upper limit.",
    "example": "A teacher exports a year of lessons.",
    "choices": [
        {"answer": "a", "get": "10 reports", "cost": "more exports"},
        {"answer": "b", "get": "20 reports", "cost": "a slow download"},
    ],
}
NAME = {**LIMIT, "question": "What is the button called?", "why": ""}


@pytest.fixture
def hub() -> Hub:
    """One issue with a title."""
    hub = Hub()
    hub.add_issue(ISSUE)
    hub.title_issue(ISSUE, "Export reports")
    return hub


@pytest.fixture
def context(tmp_path: Path, hub: Hub) -> PrContext[Hub]:
    """The example project on that GitHub."""
    write_settings(tmp_path)
    return PrContext(load_project(tmp_path), hub, frozenset({OWNER}), frozenset({OWNER, BOT}))


def asks(context: PrContext[Hub], *questions: object, step: str = "spec") -> str:
    """The team asks these questions; the text it then posted last."""
    outcome = ask(context, ISSUE, step=step, text=json.dumps(questions))
    assert outcome.code == 0, outcome.stderr
    return context.github.comments(ISSUE)[-1].body


def without(field: str) -> dict[str, object]:
    """The question with one field left out."""
    return {key: value for key, value in LIMIT.items() if key != field}


def in_order(text: str, *parts: str) -> None:
    """Each part is in the text, and in this order."""
    places = [text.index(part) for part in parts]
    assert places == sorted(places), text


@pytest.mark.spec080_AC6
def test_a_question_shows_the_recommendation_then_the_problem_then_the_choices(
    context: PrContext[Hub],
) -> None:
    """The parts of a question come in the order the owner reads them."""
    in_order(
        asks(context, LIMIT),
        "1. How many reports can be exported at once?",
        "Recommended: `a`, it fits one file",
        "An export has no upper limit.",
        "For example:** A teacher exports a year of lessons.",
        "`a`. You get: 10 reports. It costs: more exports.",
        "`b`. You get: 20 reports. It costs: a slow download.",
    )


@pytest.mark.spec080_AC6
def test_details_come_after_the_questions(context: PrContext[Hub]) -> None:
    """Links and other detail are shown after the questions."""
    text = json.dumps({"questions": [LIMIT], "details": "Like issue 12."})
    ask(context, ISSUE, step="spec", text=text)
    in_order(context.github.comments(ISSUE)[-1].body, "`b`. You get", "Like issue 12.")


@pytest.mark.spec080_AC7
def test_the_comment_starts_with_the_count_and_says_once_where_the_ticket_stands(
    context: PrContext[Hub],
) -> None:
    """The top of the comment says how many answers and where the ticket stands."""
    body = asks(context, LIMIT, NAME, LIMIT)
    in_order(
        body,
        "3 answers needed. The line at the end takes every recommendation.",
        '**Where we are:** "Export reports". After your answers the team writes the spec',
        "1. How many",
        "Example: `/run-next` 1 a, 2 a, 3 a",
    )
    assert body.count("Where we are") == 1


@pytest.mark.spec080_AC10
def test_every_missing_part_is_named_together_and_nothing_is_posted(
    hub: Hub, context: PrContext[Hub]
) -> None:
    """All gaps of all questions are named at once."""
    no_cost = {**LIMIT, "choices": [LIMIT["choices"][0], {"answer": "b", "get": "20"}]}
    text = json.dumps([without("example"), no_cost, without("problem"), without("choices")])
    outcome = ask(context, ISSUE, step="spec", text=text)
    assert outcome.code == 1
    for problem in (
        "Question 1 has no example.",
        "Question 2, choice b has no cost.",
        "Question 3 has no problem.",
        "Question 4 needs two or more choices.",
    ):
        assert problem in outcome.stderr
    assert hub.comments(ISSUE) == []


@pytest.mark.spec080_AC10
def test_the_recommendation_is_one_of_the_answers(context: PrContext[Hub]) -> None:
    """A recommendation that is no answer is refused."""
    outcome = ask(context, ISSUE, step="spec", text=json.dumps([{**LIMIT, "recommended": "c"}]))
    assert "Question 1 recommends `c`, which is not one of its answers: a, b." in outcome.stderr


@pytest.mark.spec080_AC11
def test_an_open_question_comes_again_whole_under_its_number(context: PrContext[Hub]) -> None:
    """The open question is shown again unchanged and the other is struck out."""
    first = asks(context, LIMIT, NAME)
    section = first[first.index("### 2.") : first.index("Example:")]
    assert answered(context, ISSUE, [1]).code == 0
    again = asks(context)
    assert section in again
    assert "How many reports" not in again
    struck = context.github.comments(ISSUE)[0].body
    assert "~~1. How many reports can be exported at once?~~" in struck
    assert section in struck


@pytest.mark.spec080_AC11
def test_a_comment_in_the_old_form_is_still_answered(hub: Hub, context: PrContext[Hub]) -> None:
    """Questions asked before parts were kept still work."""
    old = (
        "Your turn.\n\n1. Keep it?\n   Recommended: `yes`\n\n"
        "<!-- harness-questions v1 project=example step=spec count=1 -->"
    )
    hub.said[ISSUE] = [Comment(1, old, BOT)]
    assert [q.number for q in open_questions([old])] == [1]
    assert "\n### 2. " in asks(context, LIMIT)
    assert answered(context, ISSUE, [1]).code == 0
    assert "~~Keep it?~~" in hub.comments(ISSUE)[0].body


@pytest.mark.spec080_AC6
def test_the_interview_asks_without_state_line_label_or_command(
    hub: Hub, context: PrContext[Hub]
) -> None:
    """An interview comment changes no label and names no run command."""
    body = asks(context, LIMIT, step="interview")
    assert body.startswith("1 answer needed.")
    assert "Example: 1 a" in body
    assert "/run-next" not in body
    assert "`/create`" in body
    assert hub.labels(ISSUE) == ()
    assert question_counts(hub.comments(ISSUE), project="example", trusted=context.trusted) == {}


@pytest.mark.spec080_AC3
def test_no_pull_request_is_opened_while_a_spec_question_is_open(
    checkout: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The pull request waits for the answer."""
    write_settings(checkout)
    monkeypatch.setenv("HARNESS_OWNER", OWNER)
    monkeypatch.setenv("VIDHI_AGENT_SLUG", BOT.removesuffix("[bot]"))
    github = Pulls(labels=[])
    asked = (
        "1. Keep it?\n   Recommended: `yes`\n"
        "<!-- harness-questions v1 project=example step=spec count=1 -->"
    )
    github.stored = [Comment(1, asked, BOT)]
    team_github.push(Pulls(), checkout)

    refused = team_github.open_pull(github, checkout, "Spec 1", "Closes #7\n", [])
    assert refused.code == 1
    assert "Not opened: question 1 on issue 7 is still open." in refused.stderr

    github.stored = [Comment(1, asked.replace("Keep it?", "~~Keep it?~~"), BOT)]
    assert team_github.open_pull(github, checkout, "Spec 1", "Closes #7\n", []).code == 0


def start(folder: Path, role: str | None) -> str:
    """What a session is shown when it starts."""
    said, errors = io.StringIO(), io.StringIO()
    event = json.dumps({"hook_event_name": "SessionStart"})
    code = run_event(
        io.StringIO(event), said, errors, role=role, project_dir=folder, rules_dir=ROOT / "rules"
    )
    assert code == 0, errors.getvalue()
    return said.getvalue()


@pytest.mark.spec080_AC12
def test_a_session_run_by_hand_in_a_project_is_shown_the_rules(tmp_path: Path) -> None:
    """Only a project with the harness shows the short rules."""
    assert start(tmp_path, None) == ""
    write_settings(tmp_path)
    shown = " ".join(start(tmp_path, None).split())
    for angle in ("Who", "Input", "State", "Surroundings", "Dependencies", "Consequences"):
        assert angle in shown
    assert "merging" in shown
    assert "For example" in shown


def folded(path: str) -> str:
    """A file's text with line wraps folded away."""
    return re.sub(r"\s+", " ", (ROOT / path).read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    ("path", "phrases"),
    [
        pytest.param(
            "skills/spec/SKILL.md",
            ["What the issue asks", "Six angles", "does not apply, because", "Not tried:"],
            marks=[pytest.mark.spec080_AC1, pytest.mark.spec080_AC2, pytest.mark.spec080_AC5],
        ),
        pytest.param(
            "skills/spec-review/SKILL.md",
            [
                "This choice must be asked before the spec.",
                "The angle <name> is missing.",
                "in neither",
            ],
            marks=pytest.mark.spec080_AC4,
        ),
        pytest.param(
            "skills/issue/SKILL.md",
            ["--step interview", "where the ticket stands before your first question"],
            marks=pytest.mark.spec080_AC8,
        ),
        pytest.param(
            "rules/core/writing.md",
            ["understood with nothing else read"],
            marks=pytest.mark.spec080_AC9,
        ),
    ],
)
def test_the_rule_is_written_where_it_is_read(path: str, phrases: list[str]) -> None:
    """The step instructions hold the rule."""
    text = folded(path)
    for phrase in phrases:
        assert phrase in text


@pytest.mark.spec080_AC2
def test_the_old_list_of_blind_spots_is_gone() -> None:
    """The old list no longer stands beside the six angles."""
    assert "another user's data, failure upstream" not in folded("skills/spec/SKILL.md")


def refused(context: PrContext[Hub], *questions: object, step: str = "spec") -> str:
    """The team asks these questions and is refused; what it is told."""
    outcome = ask(context, ISSUE, step=step, text=json.dumps(questions))
    assert outcome.code == 1
    assert context.github.comments(ISSUE) == []
    return outcome.stderr


DESIGN = {key: value for key, value in LIMIT.items() if key != "choices"} | {
    "recommended": "a",
    "options": [{"name": "x"}, {"name": "y"}],
}


@pytest.mark.spec080_AC10
@pytest.mark.parametrize("step", ["spec", "interview"])
def test_only_the_plan_step_asks_designs(context: PrContext[Hub], step: str) -> None:
    """A design without its points cannot slip in through another step."""
    assert "Question 1 has designs" in refused(context, DESIGN, step=step)


@pytest.mark.spec080_AC10
def test_gaps_of_designs_and_plain_questions_come_in_one_message(context: PrContext[Hub]) -> None:
    """Nothing is held back for a second try."""
    said = refused(context, without("example"), DESIGN, step="plan")
    assert "Question 1 has no example." in said
    assert "Question 2: Option a does not say" in said


@pytest.mark.spec080_AC10
def test_a_choice_with_no_answer_hides_no_other_gap(context: PrContext[Hub]) -> None:
    """Every choice is looked at."""
    choices = [{"get": "1", "cost": "2"}, {"answer": "a", "get": "3"}]
    said = refused(context, {**LIMIT, "choices": choices})
    assert "choice 1 has no answer." in said
    assert "choice a has no cost." in said


def test_text_in_a_title_asks_no_question(hub: Hub, context: PrContext[Hub]) -> None:
    """A ticket's title is shown as words, never read as the team's record."""
    hub.title_issue(ISSUE, "Export <!-- harness-asked v1 project=example data=abc --> ~~now~~")
    body = asks(context, LIMIT)
    assert body.count("<!-- harness-asked") == 1
    assert [q.number for q in open_questions([body])] == [1]


def test_long_text_in_another_script_fits_in_a_comment(context: PrContext[Hub]) -> None:
    """Eight long questions stay under the size GitHub accepts."""
    long = {**LIMIT, "problem": "\u0928\u092e\u0938\u094d\u0924\u0947 " * 150}
    assert len(asks(context, *[long] * 8)) < 65000


@pytest.mark.spec080_AC11
def test_a_question_edited_by_hand_is_still_struck_out(context: PrContext[Hub]) -> None:
    """A changed line does not keep an answered question looking open."""
    asks(context, LIMIT, NAME)
    first = context.github.comments(ISSUE)[0]
    context.github.update_comment(first.id, first.body.replace("no upper limit", "no limit"))
    assert answered(context, ISSUE, [1]).code == 0
    assert "~~1. How many" in context.github.comments(ISSUE)[0].body
