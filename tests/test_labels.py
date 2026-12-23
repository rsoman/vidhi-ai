"""Setup creates the labels the harness uses, and the health check asks for them (spec 052)."""

import re
from pathlib import Path

import pytest

from tests.ghfake import FakeGh
from tests.test_doctor_github import _good_gh, _installed
from tests.test_doctor_github import project as project
from tests.test_setup_command import NOW, Script, _run
from tests.test_setup_command import repo as repo
from vidhi.core import constants
from vidhi.core.interview import INTERVIEW
from vidhi.core.labels import LABELS
from vidhi.core.onboarding import ONBOARDING
from vidhi.core.pipeline_trigger import READY
from vidhi.services.doctor import diagnose
from vidhi.services.review import RE_REVIEW

ROOT = Path(__file__).resolve().parents[1]
ALL = {
    "ready", "interview", "onboarding", "screens", "re-review", "feature", "bug", "follow-up",
    "owner:ai", "owner:human", "ai:spec-review", "ai:needs-human", "ai:needs-spec", "ai:stuck",
    "ai:disputed", "ai:ready-to-merge", "ai:pipeline", "ai:queued", "ai:running",
    "ai:pipeline-halted", "ai:architecture-review",
}  # fmt: skip
# GitHub gives every new repository these.
GITHUBS_OWN = [
    "bug", "documentation", "duplicate", "enhancement", "good first issue", "help wanted",
    "invalid", "question", "wontfix",
]  # fmt: skip
# Where the harness, its workflows and the team's instructions name labels.
PLACES = ("src", "skills", "agents", "rules", "templates", "project-template", ".github/workflows")
# vidhi-ai's own release workflow and issue templates' field names are not the harness's labels.
NOT_HARNESS = ("release.yml",)
# How a label is named: by its prefix, in a workflow's condition, in an issue template, in prose.
NAMED = (
    r"\b(?:ai|owner):(?:[a-z]+(?:-[a-z]+)*)\b(?![:/])",
    r"label(?:s\.\*)?\.name(?: ==|,) '([a-z:-]+)'",
    r"(?m)^labels: \[\"([a-z:-]+)\"\]",
    r"\blabel(?:led|s)? (?:it )?`([a-z:-]+)`",
    r"`([a-z:-]+)` label\b",
)


def _posted(gh: FakeGh) -> dict[str, str]:
    """The labels setup created, with their descriptions."""
    wanted = "repos/acme/shop/labels"
    made = [body for method, path, body in gh.calls if method == "POST" and path == wanted]
    return {body["name"]: body["description"] for body in made}


def _writes(gh: FakeGh) -> list[tuple[str, str]]:
    """Every call about labels that changes something."""
    return [(m, p) for m, p, _ in gh.calls if "/labels" in p and m != "GET"]


def _setup(repo: Path, gh: FakeGh, answer: str = "y") -> tuple[int, str, Script]:
    """Run setup, answering the question about the labels this way and the others with yes."""
    script = Script({**NOW, "Apply: labels": answer, "Apply": "y"})
    code, out = _run(repo, script, gh=gh)
    return code, out, script


@pytest.mark.spec052_AC1
def test_the_list_holds_exactly_the_harness_labels() -> None:
    assert set(LABELS) == ALL


@pytest.mark.spec052_AC1
def test_every_label_named_anywhere_is_in_the_list() -> None:
    named = {value for name, value in vars(constants).items() if name.endswith("_LABEL")}
    named |= {READY, INTERVIEW, ONBOARDING, RE_REVIEW}
    for place in PLACES:
        for path in (ROOT / place).rglob("*"):
            if path.suffix not in (".py", ".md", ".yml") or path.name in NOT_HARNESS:
                continue
            text = path.read_text(encoding="utf-8")
            for pattern in NAMED:
                named |= {m.group(m.lastindex or 0) for m in re.finditer(pattern, text)}
    assert named - ALL == set()
    assert ALL - named == set()


@pytest.mark.spec052_AC1
def test_the_guide_lists_each_label_with_its_meaning_and_who_sets_it() -> None:
    guide = (ROOT / "docs" / "setup-guide.md").read_text(encoding="utf-8")
    section = guide.split("### Labels this version needs")[1].split("\n### ")[0]
    rows = re.findall(r"(?m)^\| `([^`]+)` \| ([^|]+) \| ([^|]+) \|$", section)
    assert {name for name, _, _ in rows} == ALL
    assert len(rows) == len(ALL)


@pytest.mark.spec052_AC2
@pytest.mark.spec052_AC3
def test_one_yes_creates_every_missing_label_with_a_description(repo: Path) -> None:
    gh = FakeGh(labels=list(GITHUBS_OWN))
    code, out, script = _setup(repo, gh)
    assert code == 0, out
    assert len([p for p in script.prompts if p.startswith("Apply: labels")]) == 1
    posted = _posted(gh)
    assert set(posted) == ALL - {"bug"}
    assert all(0 < len(text) <= 100 for text in posted.values())
    assert all(name in out for name in ALL - {"bug"})


@pytest.mark.spec052_AC2
def test_a_no_creates_none(repo: Path) -> None:
    gh = FakeGh(labels=list(GITHUBS_OWN))
    code, out, _ = _setup(repo, gh, "n")
    assert code == 0
    assert _writes(gh) == []
    assert "Skipped: 1 (labels)" in out


@pytest.mark.spec052_AC4
def test_a_label_that_exists_in_any_case_or_color_is_left_alone(repo: Path) -> None:
    there = [name for name in ALL if name not in ("ready", "screens")]
    gh = FakeGh(labels=[*there, "Ready"])
    _setup(repo, gh)
    assert set(_posted(gh)) == {"screens"}
    assert _writes(gh) == [("POST", "repos/acme/shop/labels")]


@pytest.mark.spec052_AC5
def test_with_every_label_there_setup_says_so_and_asks_nothing(repo: Path) -> None:
    # More labels than fit on one page of GitHub's answer, the harness's on the second page.
    gh = FakeGh(labels=[*(f"area:{n}" for n in range(130)), *sorted(ALL)])
    _, out, script = _setup(repo, gh)
    assert "labels: all there" in out
    assert not [p for p in script.prompts if p.startswith("Apply: labels")]
    assert _writes(gh) == []


@pytest.mark.spec052_AC5
def test_a_second_setup_changes_nothing(repo: Path) -> None:
    gh = FakeGh(labels=list(GITHUBS_OWN))
    _setup(repo, gh)
    gh.calls.clear()
    _, out, _ = _setup(repo, gh)
    assert "labels: all there" in out
    assert _writes(gh) == []


@pytest.mark.spec052_AC6
def test_a_refused_label_is_named_and_the_others_are_still_created(repo: Path) -> None:
    gh = FakeGh(labels=list(GITHUBS_OWN), refuse_labels={"screens": "Not allowed (HTTP 403)"})
    code, out, _ = _setup(repo, gh)
    assert code == 1
    assert "Refused: labels: screens: Not allowed (HTTP 403)" in out
    assert ALL - {"screens"} <= set(gh.labels)


@pytest.mark.spec052_AC8
def test_setup_that_cannot_read_the_labels_creates_none_and_says_why(repo: Path) -> None:
    refuse = {r"GET repos/acme/shop/labels.*": "Not allowed (HTTP 403)"}
    gh = FakeGh(labels=[], refuse=refuse)
    code, out, _ = _setup(repo, gh)
    assert code == 1
    assert "Not allowed (HTTP 403)" in out
    assert _writes(gh) == []


def _health(project: Path, gh: FakeGh) -> tuple[int, str]:
    """The health check's exit code and everything it says."""
    outcome = diagnose(
        project,
        generic_dir=ROOT / "rules",
        running_version="0.2.0",
        github=gh,
        app_slug=_installed,
    )
    return outcome.code, outcome.stdout + outcome.stderr


@pytest.mark.spec052_AC7
def test_the_health_check_names_all_missing_labels_and_the_command(project: Path) -> None:
    gh = _good_gh()
    gh.labels = [name for name in gh.labels if name not in ("ready", "screens")]
    code, said = _health(project, gh)
    assert code == 1
    assert "labels: missing ready, screens. Run `harness-init` to create them." in said


@pytest.mark.spec052_AC7
def test_the_health_check_passes_with_every_label(project: Path) -> None:
    code, said = _health(project, _good_gh())
    assert code == 0, said
    assert "labels: all there" in said


@pytest.mark.spec052_AC8
def test_the_health_check_does_not_pass_when_it_cannot_read_the_labels(project: Path) -> None:
    gh = _good_gh()
    gh.refuse = {r"GET repos/acme/shop/labels.*": "Not allowed (HTTP 403)"}
    code, said = _health(project, gh)
    assert code == 1
    assert "labels: not checked" in said
    assert "Not allowed (HTTP 403)" in said


@pytest.mark.spec052_AC10
def test_the_release_notes_name_the_command() -> None:
    notes = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8").split("\n## 0.2.0")[0]
    entry = next(part for part in notes.split("\n- **") if "spec 052" in part)
    assert "Upgrade:" in entry
    assert "harness-init" in entry.split("Upgrade:")[1]
