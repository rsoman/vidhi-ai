"""The project names the checks that must pass before merge: its settings and the health check.

The project is made from the real template; GitHub is FakeGh. The setup command's side of this
(asking for the names and requiring them) is tested in test_setup_command.py.
"""

import shutil
from pathlib import Path

import pytest

from tests.ghfake import FakeGh, good_ruleset
from vidhi.core.project import ProjectConfigError, load_project
from vidhi.services.doctor import diagnose
from vidhi.services.github_settings import REQUIRED_CHECKS, Check, github_checks

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "rules"
CHECK_NAME = "project checks"


def _project(tmp_path: Path, required: str) -> Path:
    """A project from the template, on GitHub as acme/shop, with the given required_checks line."""
    shutil.copytree(ROOT / "project-template", tmp_path, dirs_exist_ok=True)
    settings = tmp_path / ".harness" / "project.toml"
    text = settings.read_text("utf-8")
    text = text.replace('"<short-project-id>"', '"shop"').replace('"<owner>/<repo>"', '"acme/shop"')
    text = text.replace("required_checks = []", f"required_checks = {required}")
    settings.write_text(text, encoding="utf-8")
    return tmp_path


def _gh(required_on_github: tuple[str, ...]) -> FakeGh:
    """A GitHub whose default branch requires the harness's checks and the given ones."""
    return FakeGh(rulesets={7: good_ruleset((*REQUIRED_CHECKS, *required_on_github))})


def _installed() -> str:
    """The agent App check when the App acme-team is installed."""
    return "acme-team"


def _check(project: Path, gh: FakeGh) -> Check:
    """The 'project checks' result for the project."""
    checks = github_checks(gh, load_project(project), app_slug=_installed)
    (found,) = [check for check in checks if check.name == CHECK_NAME]
    return found


@pytest.mark.spec035_AC1
def test_the_settings_name_the_project_checks(tmp_path: Path) -> None:
    project = _project(tmp_path, '["CI / backend", "CI / frontend"]')
    assert load_project(project).required_checks == ("CI / backend", "CI / frontend")


@pytest.mark.spec035_AC1
def test_a_settings_file_without_the_list_has_no_project_checks(tmp_path: Path) -> None:
    project = _project(tmp_path, "[]")
    text = (project / ".harness" / "project.toml").read_text("utf-8")
    (project / ".harness" / "project.toml").write_text(
        text.replace("required_checks = []\n", ""), encoding="utf-8"
    )
    assert load_project(project).required_checks == ()


@pytest.mark.spec035_AC1
def test_a_list_that_is_not_a_list_of_names_is_refused(tmp_path: Path) -> None:
    project = _project(tmp_path, '"CI / test"')
    with pytest.raises(ProjectConfigError, match="required_checks"):
        load_project(project)


@pytest.mark.spec035_AC2
def test_an_empty_list_fails_and_explains_why(tmp_path: Path) -> None:
    found = _check(_project(tmp_path, "[]"), _gh(()))
    assert found.state == "missing"
    assert "does not run the project's full test suite" in found.detail
    assert "required_checks" in found.detail


@pytest.mark.spec035_AC2
def test_the_whole_command_exits_1_on_an_empty_list(tmp_path: Path) -> None:
    project = _project(tmp_path, "[]")
    outcome = diagnose(
        project, generic_dir=RULES, running_version="0.2.0", github=_gh(()), app_slug=_installed
    )
    assert outcome.code == 1


@pytest.mark.spec035_AC3
def test_a_list_with_only_the_harness_checks_counts_as_empty(tmp_path: Path) -> None:
    project = _project(tmp_path, '["harness/walkthrough", "test-guard / test-guard"]')
    found = _check(project, _gh(()))
    assert found.state == "missing"
    assert "does not run the project's full test suite" in found.detail


@pytest.mark.spec035_AC4
def test_a_listed_check_that_is_not_required_is_named_with_the_fix(tmp_path: Path) -> None:
    found = _check(_project(tmp_path, '["CI / test"]'), _gh(()))
    assert found.state == "missing"
    assert "CI / test" in found.detail
    assert "ruleset" in found.detail


@pytest.mark.spec035_AC4
def test_a_listed_check_that_is_required_passes(tmp_path: Path) -> None:
    found = _check(_project(tmp_path, '["CI / test"]'), _gh(("CI / test",)))
    assert found.state == "ok"


@pytest.mark.spec035_AC5
def test_every_check_that_is_not_required_is_named_in_one_run(tmp_path: Path) -> None:
    project = _project(tmp_path, '["CI / backend", "CI / frontend", "CI / docs"]')
    found = _check(project, _gh(("CI / docs",)))
    assert found.state == "missing"
    assert "CI / backend" in found.detail and "CI / frontend" in found.detail
    assert "CI / docs" not in found.detail


@pytest.mark.spec035_AC6
def test_rules_that_cannot_be_read_are_not_checked_and_not_passed(tmp_path: Path) -> None:
    gh = _gh(("CI / test",))
    gh.refuse = {"GET repos/acme/shop/rulesets/7": "Must have admin rights (HTTP 403)"}
    found = _check(_project(tmp_path, '["CI / test"]'), gh)
    assert found.state == "not checked"
    assert "Must have admin rights" in found.detail


@pytest.mark.spec035_AC11
def test_the_setup_guide_says_the_harness_does_not_run_the_projects_suite() -> None:
    guide = (ROOT / "docs" / "setup-guide.md").read_text("utf-8")
    assert "does not run the project's full test suite" in guide
    assert "required_checks" in guide


@pytest.mark.spec035_AC12
def test_the_release_notes_mark_the_change_as_breaking() -> None:
    changelog = (ROOT / "CHANGELOG.md").read_text("utf-8")
    section = changelog.split("## 0.3.0", 1)[1].split("\n## ", 1)[0]
    assert "required_checks" in section
    assert "Breaking" in section
