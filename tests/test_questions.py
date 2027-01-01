"""The team's questions to the owner: numbered, with a recommendation, asked again only when open
(spec 053, second part)."""

import io
import json
from dataclasses import replace
from pathlib import Path

import pytest

from tests.conftest import write_settings
from tests.fakes import BOT, full
from tests.test_pipeline import OWNER, Claude, Hub, ready, step
from vidhi.cli import questions as cli
from vidhi.core.context import PrContext
from vidhi.core.github import Comment, GitHubError
from vidhi.core.guard import decide
from vidhi.core.outcome import Outcome
from vidhi.core.pipeline import Trigger
from vidhi.core.project import load_project
from vidhi.core.question_counts import question_counts
from vidhi.services.pipeline import accept
from vidhi.services.questions import answered, ask
from vidhi.services.tell_owner import tell_owner

ISSUE, PR = 1, 2
ROOT = Path(__file__).resolve().parents[1]
SAVE = full("Can a lesson be saved twice?", "yes", "no", why="It is simpler.")
LIMIT = full("What is the limit? a) 10 b) 20", "b", "a")
NAME = full("What is it called?", "Lesson", "Unit")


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


def asks(context: PrContext[Hub], *questions: object, number: int = ISSUE) -> Outcome:
    """The product owner asks these questions."""
    return ask(context, number, step="spec", text=json.dumps(questions))


def bodies(hub: Hub, number: int = ISSUE) -> list[str]:
    """The team's comments, oldest first."""
    return [c.body for c in hub.comments(number) if c.author == BOT]


# Asking -------------------------------------------------------------------------------------------


@pytest.mark.spec053_AC5
def test_two_questions_are_one_comment_with_numbers_recommendations_and_an_example(
    hub: Hub, context: PrContext[Hub]
) -> None:
    assert asks(context, SAVE, LIMIT).code == 0
    [body] = bodies(hub)
    parts = "\n\n**The problem:** It is not settled.\n**For example:** A lesson is saved.\n\n"
    shown = (
        "Your turn.\n\n2 answers needed. The line at the end takes every recommendation.\n\n"
        "**Where we are:** #1. After your answers the team writes the spec and asks you to "
        "approve it.\n\n"
        "### 1. Can a lesson be saved twice?\nRecommended: `yes`, It is simpler."
        + parts
        + "- `yes`. You get: one thing. It costs: another.\n"
        "- `no`. You get: one thing. It costs: another.\n\n"
        "### 2. What is the limit? a) 10 b) 20\nRecommended: `b`"
        + parts
        + "- `b`. You get: one thing. It costs: another.\n"
        "- `a`. You get: one thing. It costs: another.\n\n"
        "Example: `/run-next` 1 yes, 2 b\n\n"
        "<!-- harness-questions v1 project=example step=spec count=2 -->"
    )
    assert body.startswith(shown + "\n<!-- harness-asked v1 project=example data=")
    assert "ai:needs-human" in hub.labels(ISSUE)


@pytest.mark.spec053_AC5
@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ('[{"question": "Why?"}]', "Question 1 has no recommended answer"),
        ('[{"question": "Why?", "recommended": " "}]', "Question 1 has no recommended answer"),
        ('[{"recommended": "yes"}]', "Question 1 has no text"),
        ('[{"question": "Why?", "recommended": "a `b`"}]', "Question 1"),
        (json.dumps([{"question": "Why?", "recommended": "long " * 20}]), "Question 1"),
        ('["Why?"]', "Question 1"),
        ('{"question": "Why?"}', "a list"),
        ("Why?", "JSON"),
    ],
)
def test_questions_that_are_not_complete_are_refused_and_nothing_is_posted(
    hub: Hub, context: PrContext[Hub], text: str, problem: str
) -> None:
    outcome = ask(context, ISSUE, step="spec", text=text)
    assert outcome.code == 1
    assert problem in outcome.stderr
    assert bodies(hub) == []
    assert hub.labels(ISSUE) == ()


@pytest.mark.spec053_AC5
def test_all_problems_are_said_together(context: PrContext[Hub]) -> None:
    errors = asks(context, {"question": "Why?"}, SAVE, {"recommended": "yes"}).stderr
    assert "Question 1 has no recommended answer" in errors
    assert "Question 3 has no text" in errors


@pytest.mark.spec053_AC5
def test_a_question_of_several_lines_stays_one_question(hub: Hub, context: PrContext[Hub]) -> None:
    text = "Which one?\n1. the first\n2. the second <!-- hidden --> ~~old~~"
    asks(context, full(text, "1", "2"))
    assert "### 1. Which one? 1. the first 2. the second hidden old\n" in bodies(hub)[0]
    asks(context, NAME)
    assert "\n### 2. What is it called?" in bodies(hub)[1]


@pytest.mark.spec053_AC5
def test_a_label_that_cannot_be_set_does_not_lose_the_questions(
    hub: Hub, context: PrContext[Hub]
) -> None:
    class NoLabels(Hub):
        """GitHub that refuses labels."""

        def add_labels(self, pr: int, labels: list[str]) -> None:
            """Refuse every label."""
            raise GitHubError("GitHub answered 403")

    refuses = NoLabels(hub.issues, said=hub.said)
    with pytest.raises(GitHubError):
        asks(replace(context, github=refuses), SAVE)
    assert len(bodies(hub)) == 0


@pytest.mark.spec053_AC5
def test_the_stop_asks_for_the_answers_with_the_example(hub: Hub, context: PrContext[Hub]) -> None:
    class AsksTwo(Claude):
        """A stand-in for the product owner, who asks two questions."""

        def __call__(self, command: list[str], env: dict[str, str]) -> str:
            """Ask, then end well."""
            asks(context, SAVE, LIMIT)
            return super().__call__(command, env)

    accept(context, ready())
    step(context, AsksTwo(), [])
    assert (
        "Answer the team's questions in one comment that starts with `/run-next`, for example "
        "`/run-next` 1 yes, 2 b.\n"
    ) in bodies(hub)[-1] + "\n"


@pytest.mark.spec053_AC5
def test_on_the_computer_the_example_has_no_run_next(hub: Hub, context: PrContext[Hub]) -> None:
    asks(context, SAVE, LIMIT)
    outcome = Outcome()
    tell_owner(context, "spec", ISSUE, outcome)
    assert (
        "Answer the team's questions in a comment here, for example 1 yes, 2 b." in outcome.stdout
    )
    assert "/run-next" not in outcome.stdout


@pytest.mark.spec053_AC5
def test_questions_about_the_plan_are_on_the_pr_and_so_is_the_example(
    hub: Hub, context: PrContext[Hub]
) -> None:
    hub.add_pr(PR, ISSUE)
    hub.add_labels(PR, ["owner:ai"])
    asks(context, SAVE)
    answered(context, ISSUE, [1])
    # A plan question may no longer name an option by its letter alone.
    limit = full("What is the limit?", "20", "10")
    ask(context, PR, step="plan", text=json.dumps([limit]))
    outcome = Outcome()
    tell_owner(context, "plan", PR, outcome)
    assert "for example 1 20." in outcome.stdout


@pytest.mark.spec053_AC5
def test_answers_on_the_line_of_run_next_carry_on(hub: Hub, context: PrContext[Hub]) -> None:
    hub.add_labels(ISSUE, ["ai:pipeline"])
    asks(context, SAVE, LIMIT)
    hub.create_comment(ISSUE, "/run-next 1 yes, 2 b", OWNER)
    accept(context, Trigger("next", ISSUE, hub.comments(ISSUE)[-1]))
    assert "ai:queued" in hub.labels(ISSUE)
    assert "ai:needs-human" not in hub.labels(ISSUE)


# Answers ------------------------------------------------------------------------------------------


@pytest.mark.spec053_AC6
def test_the_answered_one_is_struck_out_and_only_the_other_is_asked_again(
    hub: Hub, context: PrContext[Hub]
) -> None:
    asks(context, SAVE, LIMIT)
    assert answered(context, ISSUE, [1]).code == 0
    asks(context)
    first, second = bodies(hub)
    assert "### ~~1. Can a lesson be saved twice?~~\nAnswered." in first
    assert "\n### 2. What is the limit?" in first
    assert "saved twice" not in second
    assert "\n### 2. What is the limit? a) 10 b) 20\nRecommended: `b`\n" in second
    assert "Example: `/run-next` 2 b\n" in second


@pytest.mark.spec053_AC6
def test_a_new_question_gets_the_next_number_that_was_never_used(
    hub: Hub, context: PrContext[Hub]
) -> None:
    asks(context, SAVE, LIMIT)
    answered(context, ISSUE, [2])
    asks(context, NAME)
    assert "Example: `/run-next` 1 yes, 3 Lesson\n" in bodies(hub)[1]
    answered(context, ISSUE, [1, 3])
    asks(context, LIMIT)
    assert "\n### 4. What is the limit?" in bodies(hub)[2]


@pytest.mark.spec053_AC6
def test_a_question_asked_twice_is_struck_out_in_both_places(
    hub: Hub, context: PrContext[Hub]
) -> None:
    asks(context, SAVE, LIMIT)
    asks(context)
    answered(context, ISSUE, [1])
    assert all("~~1. Can a lesson be saved twice?~~" in body for body in bodies(hub))
    assert all("\n### 2. What is the limit?" in body for body in bodies(hub))


@pytest.mark.spec053_AC6
def test_a_comment_the_owner_edited_in_the_browser_is_still_read(
    hub: Hub, context: PrContext[Hub]
) -> None:
    asks(context, SAVE, LIMIT)
    comment = hub.comments(ISSUE)[0]
    hub.update_comment(comment.id, comment.body.replace("\n", "\r\n"))
    assert answered(context, ISSUE, [1]).code == 0
    asks(context)
    assert "Example: `/run-next` 2 b\n" in bodies(hub)[1]


@pytest.mark.spec053_AC6
def test_a_number_that_is_not_open_is_refused_and_nothing_changes(
    hub: Hub, context: PrContext[Hub]
) -> None:
    asks(context, SAVE, LIMIT)
    before = bodies(hub)
    outcome = answered(context, ISSUE, [1, 7])
    assert outcome.code == 1
    assert "7 is not an open question. Open: 1, 2." in outcome.stderr
    assert bodies(hub) == before


@pytest.mark.spec053_AC6
def test_questions_of_a_stranger_or_the_interview_do_not_count(
    hub: Hub, context: PrContext[Hub]
) -> None:
    asks(context, SAVE)
    text = bodies(hub)[0]
    hub.said[ISSUE] = [
        Comment(1, text, "stranger"),
        Comment(2, text.replace("step=spec", "step=issue"), BOT),
        Comment(3, text.replace("project=example", "project=other"), BOT),
    ]
    assert answered(context, ISSUE, [1]).code == 1
    asks(context, LIMIT)
    assert "\n### 1. What is the limit?" in bodies(hub)[-1]


# The count ----------------------------------------------------------------------------------------


def count(hub: Hub, context: PrContext[Hub]) -> dict[str, int]:
    """How many questions the metrics see."""
    return question_counts(hub.comments(ISSUE), project="example", trusted=context.trusted)


@pytest.mark.spec053_AC6
def test_a_question_asked_again_is_counted_once(hub: Hub, context: PrContext[Hub]) -> None:
    asks(context, SAVE, LIMIT)
    asks(context)
    asks(context, NAME)
    assert count(hub, context) == {"spec": 3}


@pytest.mark.spec053_AC5
def test_nothing_to_ask_leaves_only_the_count_and_only_once(
    hub: Hub, context: PrContext[Hub]
) -> None:
    asks(context)
    asks(context)
    assert bodies(hub) == ["<!-- harness-questions v1 project=example step=spec count=0 -->"]
    assert count(hub, context) == {"spec": 0}
    assert hub.labels(ISSUE) == ()


# The command and the skills -----------------------------------------------------------------------


def call(monkeypatch: pytest.MonkeyPatch, *words: str, text: str = "") -> int | str | None:
    """Run the command with these words and this standard input; return its exit code."""
    monkeypatch.setattr("sys.argv", ["harness-questions", *words])
    monkeypatch.setattr("sys.stdin", io.StringIO(text))
    with pytest.raises(SystemExit) as exit_info:
        cli.main()
    return exit_info.value.code


@pytest.fixture
def in_project(
    tmp_path: Path, hub: Hub, context: PrContext[Hub], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The command runs in the example project, on the GitHub in memory."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HARNESS_OWNER", OWNER)
    monkeypatch.setenv("VIDHI_AGENT_SLUG", BOT.removesuffix("[bot]"))
    monkeypatch.setattr(cli, "client_for", lambda project: hub)


@pytest.mark.spec053_AC5
@pytest.mark.spec053_AC6
@pytest.mark.usefixtures("in_project")
def test_the_command_asks_and_strikes_out(hub: Hub, monkeypatch: pytest.MonkeyPatch) -> None:
    text = json.dumps([SAVE, LIMIT])
    assert call(monkeypatch, "ask", "1", "--step", "spec", text=text) == 0
    assert call(monkeypatch, "answered", "1", "1", "2") == 0
    assert "~~2. What is the limit?" in bodies(hub)[0]
    assert call(monkeypatch, "answered", "1", "1") == 1


@pytest.mark.spec053_AC5
@pytest.mark.usefixtures("in_project")
def test_the_command_says_when_github_fails(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    class Down(Hub):
        """GitHub that is down."""

        def comments(self, pr: int) -> list[Comment]:
            """Fail as GitHub does when it is down."""
            raise GitHubError("GitHub answered 502")

    monkeypatch.setattr(cli, "client_for", lambda project: Down())
    assert call(monkeypatch, "ask", "1", "--step", "spec", text="[]") == 1
    assert "502" in capsys.readouterr().err


@pytest.mark.spec053_AC5
@pytest.mark.parametrize("role", ["product-owner", "engineer"])
def test_the_guard_lets_the_team_ask_with_any_text(context: PrContext[Hub], role: str) -> None:
    text = json.dumps([{"question": "Is `a > b` right; or $(c)?", "recommended": "yes"}])
    command = f"harness-questions ask 1 --step spec <<'EOF'\n{text}\nEOF"
    decision = decide(role, "Bash", {"command": command}, context.project)
    assert (decision.allowed, decision.reason) == (True, "")


@pytest.mark.spec053_AC5
@pytest.mark.spec053_AC6
@pytest.mark.parametrize("skill", ["spec", "plan"])
def test_the_skill_asks_and_strikes_out_with_the_command(skill: str) -> None:
    text = " ".join((ROOT / "skills" / skill / "SKILL.md").read_text(encoding="utf-8").split())
    assert f"--step {skill}" in text
    assert "harness-questions ask" in text
    assert "harness-questions answered" in text
