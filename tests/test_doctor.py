"""harness-doctor: a project's checks fail when its harness versions disagree or its rules
conflict (spec 001 AC2, AC3, AC4, AC7; ADR 0001 sections 4 and 7).

Each test copies the real project template into a temp folder, so the template itself is what a
passing project looks like, then breaks one thing.
"""

import json
import shutil
from pathlib import Path

import pytest

from tests.conftest import name_default_image
from vidhi.services.doctor import check_project, diagnose

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "rules"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A project made from project-template/, on vidhi 0.3.0."""
    shutil.copytree(ROOT / "project-template", tmp_path, dirs_exist_ok=True)
    name_default_image(tmp_path)
    return tmp_path


def _check(root: Path, running: str = "0.3.0") -> list[str]:
    """The problems harness-doctor reports for this project."""
    return check_project(root, generic_dir=RULES, running_version=running)


def test_the_project_template_passes(project: Path) -> None:
    assert _check(project) == []


def test_the_bare_template_still_lacks_only_the_default_image(tmp_path: Path) -> None:
    """Setup writes the image, so the template itself names none."""
    shutil.copytree(ROOT / "project-template", tmp_path, dirs_exist_ok=True)

    (problem,) = _check(tmp_path)

    assert "no default image" in problem


def test_a_workflow_on_another_version_is_named_with_its_version(project: Path) -> None:
    caller = project / ".github" / "workflows" / "vidhi-test-guard.yml"
    caller.write_text(caller.read_text("utf-8").replace("@v0.3.0", "@v0.4.0"), encoding="utf-8")
    problems = _check(project)
    assert problems == [
        ".github/workflows/vidhi-test-guard.yml uses vidhi v0.4.0, but "
        ".harness/project.toml names 0.3.0. Run harness-move instead of editing it by hand."
    ]


def test_the_plugin_ref_on_another_version_is_named(project: Path) -> None:
    settings = project / ".claude" / "settings.json"
    data = json.loads(settings.read_text("utf-8"))
    data["extraKnownMarketplaces"]["vidhi"]["source"]["ref"] = "main"
    settings.write_text(json.dumps(data), encoding="utf-8")
    assert _check(project) == [
        ".claude/settings.json pins the vidhi plugin to main, but .harness/project.toml names "
        "0.3.0. Run harness-move instead of editing it by hand."
    ]


def test_a_missing_plugin_pin_is_named(project: Path) -> None:
    (project / ".claude" / "settings.json").write_text("{}", encoding="utf-8")
    assert _check(project) == [
        ".claude/settings.json does not add the vidhi marketplace from rsoman/vidhi-ai with a "
        "ref: add it at v0.3.0."
    ]


def test_a_project_without_a_version_is_told_to_name_one(project: Path) -> None:
    settings = project / ".harness" / "project.toml"
    text = settings.read_text("utf-8").replace('vidhi_version = "0.3.0"\n', "")
    settings.write_text(text, encoding="utf-8")
    problems = _check(project)
    assert problems == [
        ".harness/project.toml has no vidhi_version: name the vidhi version this project uses."
    ]


def test_doctor_from_another_version_says_so(project: Path) -> None:
    """The check itself must be the version the project names, or it may judge by other rules."""
    assert _check(project, running="0.4.0") == [
        "harness-doctor is vidhi 0.4.0, but .harness/project.toml names 0.3.0: run it from the "
        "project's version."
    ]


def test_a_rule_both_replaced_and_extended_is_named(project: Path) -> None:
    """Spec 001 AC7."""
    rules = project / ".harness" / "rules" / "core"
    rules.mkdir(parents=True)
    (rules / "testing.md").write_text("Ours.\n", encoding="utf-8")
    (rules / "testing.extra.md").write_text("More.\n", encoding="utf-8")
    problems = _check(project)
    assert len(problems) == 1
    assert "core/testing" in problems[0]
    assert "both replaced" in problems[0]


def test_bad_settings_are_reported_and_nothing_else_is_checked(project: Path) -> None:
    """Spec 001 AC4: which setting is wrong and where."""
    (project / ".harness" / "project.toml").write_text("[project]\n", encoding="utf-8")
    problems = _check(project)
    assert len(problems) == 1
    assert "[paths] is missing from .harness/project.toml" in problems[0]


def test_every_problem_is_listed_at_once(project: Path) -> None:
    for caller in (project / ".github" / "workflows").glob("vidhi-*.yml"):
        caller.write_text(caller.read_text("utf-8").replace("@v0.3.0", "@v0.0.9"), "utf-8")
    # One problem per caller: architecture, metrics, pipeline, review and test guard.
    assert len(_check(project)) == 5


def test_the_command_exits_1_and_prints_each_problem(project: Path) -> None:
    (project / ".claude" / "settings.json").write_text("{}", encoding="utf-8")
    outcome = diagnose(project, generic_dir=RULES, running_version="0.3.0")
    assert outcome.code == 1
    assert "does not add the vidhi marketplace" in outcome.stderr


def test_the_command_exits_0_with_a_summary(project: Path) -> None:
    outcome = diagnose(project, generic_dir=RULES, running_version="0.3.0")
    assert outcome.code == 0, outcome.stderr
    assert "vidhi 0.3.0" in outcome.stdout


def test_vidhi_ai_itself_needs_no_plugin_pin(project: Path) -> None:
    """The repository that holds the plugin cannot pin itself to a released copy: the code under
    run is the plugin."""
    settings = project / ".harness" / "project.toml"
    settings.write_text(
        settings.read_text("utf-8").replace('"<owner>/<repo>"', '"rsoman/vidhi-ai"'),
        encoding="utf-8",
    )
    (project / ".claude" / "settings.json").unlink()
    assert _check(project) == []


def test_another_project_without_a_pin_is_still_told_to_add_one(project: Path) -> None:
    (project / ".claude" / "settings.json").unlink()
    assert len(_check(project)) == 1


def test_the_real_vidhi_ai_passes_its_own_doctor() -> None:
    from vidhi.core.run_record import vidhi_version

    assert check_project(ROOT, generic_dir=RULES, running_version=vidhi_version()) == []


@pytest.mark.spec024_AC8
def test_a_missing_pipeline_file_is_named_with_what_needs_it(project: Path) -> None:
    (project / ".github" / "workflows" / "vidhi-pipeline.yml").unlink()
    problems = _check(project)
    assert len(problems) == 1
    assert "vidhi-pipeline.yml" in problems[0]
    assert "/allow-test-change" in problems[0]
