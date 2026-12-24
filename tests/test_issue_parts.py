"""Every issue has the same parts, so someone who saw none of the discussion can read it."""

import io
from pathlib import Path

import pytest

from vidhi.cli.issue import run_issue
from vidhi.core.claude_sign_in import ON_SUBSCRIPTION
from vidhi.core.interview_draft import Draft, DraftIssue, draft_problems
from vidhi.core.issue_account import BY_COMMAND_VARIABLE
from vidhi.core.issue_shape import shape_problems
from vidhi.core.named_parts import read_parts
from vidhi.core.project import load_project
from vidhi.services.prepared_run import prepared_run

from .conftest import write_settings

ROOT = Path(__file__).parent.parent
NAMES = [
    "In short",
    "What happens today",
    "Why it matters",
    "What should happen",
    "Done when",
    "Not included",
    "Technical notes",
]


def body(without: str = "", extra_words: int = 0, **changed: str) -> str:
    """A good issue body, with one part left out, emptied or made longer."""
    texts = {name: "Some plain words." for name in NAMES}
    texts["In short"] += " word" * extra_words
    texts.update({key.replace("_", " "): value for key, value in changed.items()})
    return "\n\n".join(f"## {n}\n\n{t}" for n, t in texts.items() if n != without)


def test_a_body_with_every_part_in_order_passes() -> None:
    assert shape_problems(body()) == []


def test_not_included_may_be_left_out_and_decisions_may_be_added() -> None:
    extra = "## Decisions from the interview\n\n1. Yes.\n\n## Technical notes"
    assert shape_problems(body(without="Not included").replace("## Technical notes", extra)) == []


@pytest.mark.parametrize("name", [n for n in NAMES if n != "Not included"])
def test_a_missing_part_is_named(name: str) -> None:
    assert shape_problems(body(without=name)) == [f'"{name}" is missing']


def test_every_problem_is_named_at_once() -> None:
    text = body(without="Why it matters", extra_words=300, Done_when=" ")
    text = text.replace("## Technical notes", "## Ideas\n\nMore.\n\n## Technical notes")
    assert shape_problems(text) == [
        '"Why it matters" is missing',
        '"Done when" is empty',
        '"Ideas" is not a part of an issue',
        f'{words(text)} words before "Technical notes", at most 300',
    ]


def words(text: str) -> int:
    """The words of the parts before the technical notes."""
    found = read_parts(text, levels=(2,))
    return sum(len(part.text.split()) for part in found if part.name != "Technical notes")


def test_parts_in_another_order_are_refused() -> None:
    text = body()
    first, second = "## Why it matters", "## What happens today"
    text = text.replace(first, "## X").replace(second, first).replace("## X", second)
    assert shape_problems(text) == ['"What happens today" is out of order']


def test_the_limit_is_300_words_and_decisions_and_notes_do_not_count() -> None:
    used = words(body())
    long = "## Decisions from the interview\n\n" + "word " * 400 + "\n\n## Technical notes"
    at_limit = body(extra_words=300 - used).replace("## Technical notes", long)
    assert shape_problems(at_limit + "\n\n## More notes\n\nanything") == []
    assert shape_problems(body(extra_words=301 - used)) == [
        '301 words before "Technical notes", at most 300'
    ]


def test_a_heading_inside_code_or_a_quote_is_not_a_part() -> None:
    text = body(What_should_happen="```\n## Done when\n```\n> ## Why it matters")
    assert shape_problems(text) == []


def test_a_draft_names_what_an_issue_lacks() -> None:
    draft = Draft((DraftIssue("Save a lesson", body(without="Done when"), ("feature",)),))
    problems = draft_problems(draft, frozenset({"feature"}), frozenset(), "example")
    assert problems == ["'Save a lesson': \"Done when\" is missing."]


class Maker:
    """A GitHub that opens issues and remembers them."""

    def __init__(self) -> None:
        """Start with no issues."""
        self.made: list[str] = []

    def create_issue(
        self, title: str, body: str, labels: list[str], milestone: int | None = None
    ) -> int:
        """Keep the body and give a number."""
        self.made.append(body)
        return 5


def create(tmp_path: Path, text: str, **environ: str) -> tuple[int, str, list[str]]:
    """Run harness-issue create in a team run and return its code, output and issues made."""
    write_settings(tmp_path)
    maker = Maker()
    outcome = run_issue(
        ["create", "--title", "Save a lesson"],
        stdin=io.StringIO(text),
        environ={"GH_TOKEN": "t", "VIDHI_ISSUES_BY_COMMAND": "1", **environ},
        folder=tmp_path,
        client=lambda project, token: maker,
    )
    return outcome.code, outcome.stdout + outcome.stderr, maker.made


def test_an_onboarding_creates_a_checked_issue(tmp_path: Path) -> None:
    code, _said, made = create(tmp_path, body())
    assert (code, made) == (0, [body()])


def test_an_issue_that_lacks_a_part_is_not_created(tmp_path: Path) -> None:
    code, said, made = create(tmp_path, body(without="In short"))
    assert made == []
    assert code == 2
    assert 'The draft is not ready: "In short" is missing.' in said


@pytest.mark.parametrize(("step", "by_command"), [("onboard", True), ("spec", False)])
def test_an_onboarding_opens_issues_only_with_the_command(
    tmp_path: Path, step: str, by_command: bool
) -> None:
    write_settings(tmp_path)
    with prepared_run(
        load_project(tmp_path),
        {"PATH": "/usr/bin"},
        step=step,
        model="sonnet",
        plugin_dir=None,
        signed=ON_SUBSCRIPTION,
    ) as ready:
        assert (BY_COMMAND_VARIABLE in ready.env) is by_command


@pytest.mark.parametrize("name", ["feature.yml", "bug.yml"])
def test_the_issue_forms_offer_the_parts(name: str) -> None:
    text = (ROOT / "project-template" / ".github" / "ISSUE_TEMPLATE" / name).read_text("utf-8")
    for part in NAMES:
        assert f"label: {part}" in text, part


def test_the_product_owner_is_told_how_to_write_an_issue() -> None:
    text = " ".join((ROOT / "agents" / "product-owner.md").read_text("utf-8").split()).lower()
    assert "explain each term the first time" in text
    assert "the example before the general statement" in text
    assert "never refer to a discussion without saying what was said" in text


def test_a_smaller_heading_inside_a_part_is_its_text() -> None:
    assert shape_problems(body(What_happens_today="### Steps to reproduce\n\n1. Save.")) == []


def test_text_before_the_first_part_is_refused() -> None:
    text = "Some words first.\n\n" + body()
    assert shape_problems(text) == ['there is text before "In short"']


@pytest.mark.parametrize(
    "inside",
    ["```\n~~~\n```", "````\n```\n## Done when\n```\n````", "~~~\n```\n~~~"],
)
def test_one_kind_of_code_block_does_not_end_another(inside: str) -> None:
    assert shape_problems(body(What_should_happen=inside)) == []


def test_closing_hashes_and_list_markers_are_not_words() -> None:
    assert shape_problems(body().replace("## In short", "## In short ##")) == []
    used = words(body())
    markers = "\n".join(["- word"] * (300 - used))
    assert shape_problems(body(Done_when=f"Some plain words.\n{markers}")) == []


def test_the_command_is_refused_in_other_team_runs(tmp_path: Path) -> None:
    code, _said, made = create(tmp_path, body(), VIDHI_ISSUES_BY_COMMAND="")
    assert (code, made) == (2, [])


def test_the_interview_reads_why_its_last_draft_was_not_shown() -> None:
    text = " ".join((ROOT / "skills" / "issue" / "SKILL.md").read_text("utf-8").split())
    assert "The draft was not shown" in text
