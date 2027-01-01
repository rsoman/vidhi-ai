"""A plan follows written design rules, and a technology with no rules stops nothing."""

import io
import re
from pathlib import Path

import pytest

from tests.conftest import write_settings
from tests.test_plan_owner_page import SHEET, SMALL_SHEET, a_plan
from vidhi.cli.rules import run_cli
from vidhi.core.document_parts import plan_problems
from vidhi.core.rules import RulesError, missing_stack, resolve_rules
from vidhi.services.doctor import diagnose
from vidhi.services.plan_refusal import missing_parts

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "rules"


def _folded(path: str) -> str:
    """A file's words on one line."""
    return " ".join((ROOT / path).read_text("utf-8").split())


def _project(tmp_path: Path, stack: str) -> Path:
    """A project that lists these technologies."""
    write_settings(tmp_path)
    path = tmp_path / ".harness" / "project.toml"
    text = path.read_text("utf-8")
    text = re.sub(r"(?m)^stack = .*$", "", text).replace("[rules]\n", "")
    path.write_text(f"{text}\n[rules]\nstack = [{stack}]\n", encoding="utf-8")
    return tmp_path


@pytest.mark.spec082_AC1
def test_every_project_has_the_design_rules_marked() -> None:
    """Every project has the design rules marked."""
    text = _folded("rules/core/architecture.md")
    for words in (
        "## Design",
        "**B** A class or function has one job",
        "**B** A class hierarchy, interface or design pattern",
        "**N** Do not repeat logic",
        "**N** SOLID",
    ):
        assert words in text


@pytest.mark.spec082_AC2
def test_a_pattern_needs_a_change_it_makes_easier() -> None:
    """A pattern needs a change it makes easier."""
    text = _folded("rules/core/architecture.md")
    assert "names the change it makes easier and says what the plain version" in text
    assert "interfaces that the layer rules ask for need no such reason" in text


@pytest.mark.spec082_AC3
@pytest.mark.parametrize("name", ["python", "typescript-react"])
def test_each_language_has_design_guidance(name: str) -> None:
    """Each language has design guidance."""
    assert "## Design" in (RULES / "stack" / f"{name}.md").read_text("utf-8")


@pytest.mark.spec082_AC4
def test_a_full_plan_says_which_rules_it_applied() -> None:
    """A full plan says which rules it applied."""
    sheet = tuple(n for n in SHEET if n != "Rules applied")
    assert plan_problems(a_plan(sheet=sheet), small=False) == ["Missing: Rules applied"]
    assert plan_problems(a_plan(sheet=SMALL_SHEET), small=True) == []


@pytest.mark.spec082_AC5
def test_a_technology_with_no_rules_is_left_out_and_named(tmp_path: Path) -> None:
    """A technology with no rules is left out and named."""
    project = _project(tmp_path, '"python", "go"')
    assert missing_stack(RULES, project, ("python", "go")) == ["go"]
    names = [rule.name for rule in resolve_rules(RULES, project, ("python", "go"), "engineer")]
    assert "stack/python.md" in names
    assert "stack/go.md" not in names
    out, err = io.StringIO(), io.StringIO()
    code = run_cli(["show", "engineer"], out, err, generic_dir=RULES, project_root=project)
    assert code == 0, err.getvalue()
    assert "No rules for go." in out.getvalue()


@pytest.mark.spec082_AC5
def test_an_extra_with_nothing_to_extend_still_stops(tmp_path: Path) -> None:
    """An extra with nothing to extend still stops."""
    project = _project(tmp_path, '"go"')
    extra = project / ".harness" / "rules" / "stack" / "go.extra.md"
    extra.parent.mkdir(parents=True)
    extra.write_text("More.\n", encoding="utf-8")
    with pytest.raises(RulesError, match="no rule to extend"):
        resolve_rules(RULES, project, ("go",), "engineer")


@pytest.mark.spec082_AC5
def test_the_health_check_warns_and_does_not_fail(tmp_path: Path) -> None:
    """The health check warns and does not fail."""
    project = _project(tmp_path, '"go"')
    before = diagnose(
        _project(tmp_path / "plain", '"python"'), generic_dir=RULES, running_version="1"
    )
    outcome = diagnose(project, generic_dir=RULES, running_version="1")
    assert outcome.code == before.code
    assert len([line for line in outcome.lines if "rules" in line.text.lower()]) >= 1
    said = "\n".join(line.text for line in outcome.lines)
    assert "No rules for go. Check the spelling, or add .harness/rules/stack/go.md." in said
    assert "stack/go.md or" not in said


@pytest.mark.spec082_AC5
def test_a_plan_says_there_are_no_rules_for_a_technology() -> None:
    """A plan says there are no rules for a technology."""
    assert plan_problems(a_plan(), small=False, no_rules=("go",)) == [
        'The owner\'s page does not say "No rules for go."'
    ]
    said = a_plan(texts={"Not tried": "No rules for go."})
    assert plan_problems(said, small=False, no_rules=("go",)) == []


@pytest.mark.spec082_AC5
def test_the_sentence_must_be_on_the_owners_page() -> None:
    """The sentence must be on the owners page."""
    for place in ("Rules applied", "Choices"):
        elsewhere = a_plan(texts={place: "No rules for go."})
        assert len(plan_problems(elsewhere, small=False, no_rules=("go",))) == 1


@pytest.mark.spec082_AC5
def test_a_wrapped_sentence_still_counts() -> None:
    """A wrapped sentence still counts."""
    wrapped = a_plan(texts={"Not tried": "No rules\nfor go."})
    assert plan_problems(wrapped, small=False, no_rules=("go",)) == []


@pytest.mark.spec082_AC5
def test_a_changed_plan_is_checked_for_the_projects_technologies(tmp_path: Path) -> None:
    """A changed plan is checked for the projects technologies."""
    _project(tmp_path, '"go"')
    plan = tmp_path / "docs" / "plans" / "001-x.md"
    plan.parent.mkdir(parents=True)
    tail = "## Promises\n\n1. A.\n\n## Changes\n\nB.\n\n## Tests\n\nC.\n"
    text = a_plan(sheet=SHEET[: SHEET.index("Promises")]) + tail
    plan.write_text(text, encoding="utf-8")
    found = missing_parts(tmp_path, ["docs/plans/001-x.md"])
    assert found == ['The owner\'s page does not say "No rules for go."']


@pytest.mark.spec082_AC6
def test_a_new_technology_needs_only_its_rule_file(tmp_path: Path) -> None:
    """A new technology needs only its rule file."""
    project = _project(tmp_path, '"go"')
    rule = project / ".harness" / "rules" / "stack" / "go.md"
    rule.parent.mkdir(parents=True)
    rule.write_text("Go rules.\n", encoding="utf-8")
    assert missing_stack(RULES, project, ("go",)) == []
    names = [r.name for r in resolve_rules(RULES, project, ("go",), "lead-engineer")]
    assert "stack/go.md" in names


@pytest.mark.parametrize(
    ("path", "phrases"),
    [
        pytest.param(
            "skills/plan/SKILL.md",
            ['"Rules applied"', "No rules for", "old breach"],
            marks=[pytest.mark.spec082_AC4, pytest.mark.spec082_AC8],
        ),
        pytest.param(
            "skills/plan-challenge/SKILL.md",
            ["only for a breach of a blocking design rule", "design note", "not a finding"],
            marks=pytest.mark.spec082_AC7,
        ),
        pytest.param(
            "skills/review/SKILL.md",
            ["only for a breach of a blocking design rule", "design note", "left as it was"],
            marks=[pytest.mark.spec082_AC7, pytest.mark.spec082_AC8],
        ),
        pytest.param(
            "rules/hand-run.md",
            ["one job", "Rules applied", "No rules for", "design note", "old breach"],
            marks=pytest.mark.spec082_AC14,
        ),
    ],
)
def test_the_design_rules_are_written_where_they_are_read(path: str, phrases: list[str]) -> None:
    """The design rules are written where they are read."""
    text = _folded(path)
    for phrase in phrases:
        assert phrase in text
