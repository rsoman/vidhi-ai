"""A put-off finding and a raised report item become issues anyone can read."""

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from vidhi.core.issue_shape import PARTS, shape_problems
from vidhi.core.ledger import Finding, Ledger, LedgerError
from vidhi.core.named_parts import read_parts
from vidhi.core.plain_words import LONGEST, PlainWords
from vidhi.core.project import load_project
from vidhi.services.owner_commands import apply_owner_commands

from .arch_hub import Hub
from .arch_report import GOOD
from .test_architecture_follow_up import context_for, raise_for
from .test_every_finding_is_fixed import OWNER, _context, _found, _github

ROOT = Path(__file__).resolve().parents[1]
WORDS = {
    "title": "Saving twice loses the first save",
    "in_short": "A second save replaces the first one.",
    "what_happens": "Press Save twice and only one entry is kept.",
    "why_it_matters": "A person loses work without being told.",
    "what_should_happen": "Both saves are kept.",
    "done_when": "Saving twice shows two entries.",
}


def parts(body: str) -> dict[str, str]:
    return {part.name: part.text for part in read_parts(body, levels=(2,))}


def words_of(**changes: str) -> PlainWords:
    return PlainWords(**{**WORDS, **changes})


def test_a_finding_keeps_its_plain_words_through_the_list() -> None:
    saved = Ledger((replace(_found("R5"), plain=words_of()),)).to_comment("example")
    loaded = Ledger.from_comment(saved, project="example")
    assert loaded is not None
    assert loaded.get("R5").plain == words_of()


def test_a_finding_without_them_is_saved_as_before() -> None:
    assert '"plain"' not in Ledger((_found("R5"),)).to_comment("example")


@pytest.mark.parametrize("plain", [{"summary": "x"}, {"title": 3}, "text"])
def test_wrong_plain_words_are_refused(plain: Any) -> None:
    saved = {
        "id": "R5",
        "step": "review",
        "round": 1,
        "blocking": False,
        "confidence": "high",
        "rule": None,
        "file": None,
        "line_start": None,
        "line_end": None,
        "evidence": "x",
        "plain": plain,
    }
    with pytest.raises(LedgerError):
        Finding.from_dict(saved)


def test_a_long_word_is_cut_and_kept_on_one_line() -> None:
    finding = Finding.from_dict(
        {
            "id": "R5",
            "step": "review",
            "round": 1,
            "blocking": False,
            "confidence": "high",
            "rule": None,
            "file": None,
            "line_start": None,
            "line_end": None,
            "evidence": "x",
            "plain": {"in_short": "one\n## Done when\n" + "y" * 1000},
        }
    )
    assert finding.plain is not None
    assert "\n" not in finding.plain.in_short
    assert len(finding.plain.in_short) == LONGEST


def test_closed_findings_lose_their_words_when_the_list_is_too_big() -> None:
    big = words_of(in_short="a" * LONGEST, done_when="b" * LONGEST)
    closed = [
        replace(_found(f"R{n}"), status="resolved", history=("open", "accepted"), plain=big)
        for n in range(1, 121)
    ]
    ledger = Ledger((*closed, replace(_found("R200"), plain=big)))
    text = ledger.to_comment("example")
    loaded = Ledger.from_comment(text, project="example")
    assert loaded is not None
    assert len(text) <= 65536
    assert loaded.get("R1").plain is None
    assert loaded.get("R200").plain == big


def test_a_put_off_finding_becomes_a_readable_issue(example_repo: Path) -> None:
    project = load_project(example_repo)
    github = _github(replace(_found("R5"), plain=words_of(), file="src/a.py", line_start=3))
    github.post_as(OWNER, "/defer R5 after the release")
    apply_owner_commands(_context(project, github), pr=7)
    ((_number, title, body, _labels),) = github.issues_made
    assert title == WORDS["title"]
    assert shape_problems(body) == []
    found = parts(body)
    assert found["In short"] == WORDS["in_short"]
    assert found["What happens today"] == WORDS["what_happens"]
    assert found["Why it matters"] == WORDS["why_it_matters"]
    assert found["What should happen"] == WORDS["what_should_happen"]
    assert found["Done when"] == WORDS["done_when"]
    for text in ("#7", "R5", "src/a.py, line 3", "after the release"):
        assert text in found["Technical notes"]


def test_a_finding_made_before_still_gets_every_part(example_repo: Path) -> None:
    project = load_project(example_repo)
    github = _github(_found("R5"))
    github.post_as(OWNER, "/defer R5")
    apply_owner_commands(_context(project, github), pr=7)
    ((_number, title, body, _labels),) = github.issues_made
    assert title.startswith("R5 from PR #7")
    found = parts(body)
    assert [name for name in PARTS if name in found] == list(found)
    assert found["In short"] == found["Done when"] == "Not written"
    assert shape_problems(body) == []


def test_a_raised_report_item_becomes_a_readable_issue(tmp_path: Path) -> None:
    hub = Hub()
    context = context_for(tmp_path, hub)
    lines = "".join(
        f"- {name}: {WORDS[key]}\n"
        for name, key in (
            ("Title", "title"),
            ("In short", "in_short"),
            ("What happens today", "what_happens"),
            ("Why it matters", "why_it_matters"),
            ("What should happen", "what_should_happen"),
            ("Done when", "done_when"),
        )
    )
    text = GOOD.replace("- Impact:", lines + "- Impact:", 1)
    number = hub.add_report(
        "<!-- harness-architecture-review v1 project=example state=complete -->\n" + text
    )
    raise_for(context, number, "/raise A1")
    made = next(i for n, i in hub.issues.items() if n != number)
    assert made.title == WORDS["title"]
    assert shape_problems(made.body) == []
    assert parts(made.body)["Done when"] == WORDS["done_when"]
    assert f"#{number}" in parts(made.body)["Technical notes"]


def test_a_report_made_before_still_gets_every_part(tmp_path: Path) -> None:
    hub = Hub()
    context = context_for(tmp_path, hub)
    number = hub.add_report(
        "<!-- harness-architecture-review v1 project=example state=complete -->\n" + GOOD
    )
    raise_for(context, number, "/raise A1")
    made = next(i for n, i in hub.issues.items() if n != number)
    assert "Environment read in a service" in made.title
    assert parts(made.body)["In short"] == "Not written"
    assert shape_problems(made.body) == []


@pytest.mark.parametrize(
    "name", ["review", "qa", "bug-check", "review-tests", "spec-review", "plan-challenge"]
)
def test_each_step_that_raises_findings_writes_the_plain_words(name: str) -> None:
    text = (ROOT / "skills" / name / "SKILL.md").read_text("utf-8")
    assert "`plain`" in text
    for key in WORDS:
        assert f"`{key}`" in text


def test_the_architecture_review_writes_them_for_each_finding() -> None:
    text = (ROOT / "skills" / "architecture-review" / "SKILL.md").read_text("utf-8")
    for name in ("Title", "In short", "What happens today", "Why it matters", "Done when"):
        assert f"`- {name}: " in text
