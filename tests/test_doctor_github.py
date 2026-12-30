"""harness-doctor --github: the project's GitHub settings, checked through the owner's gh
(spec 003 AC19, AC20; ADR 0004).

The project is made from the real template; GitHub is FakeGh; the agent App check is a stand-in
function, because the real one signs in with the owner's local App key.
"""

import shutil
from pathlib import Path

import pytest

from tests.conftest import name_default_image
from tests.ghfake import (
    ADMIN_BYPASS,
    FakeGh,
    good_environment,
    good_metrics_ruleset,
    good_ruleset,
)
from vidhi.adapters.github_cli import AppCheckError
from vidhi.core.project import load_project
from vidhi.services.doctor import diagnose
from vidhi.services.github_settings import REQUIRED_CHECKS, github_checks

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "rules"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A project from the template, on GitHub as acme/shop."""
    shutil.copytree(ROOT / "project-template", tmp_path, dirs_exist_ok=True)
    name_default_image(tmp_path)
    settings = tmp_path / ".harness" / "project.toml"
    text = settings.read_text("utf-8")
    text = text.replace('"<short-project-id>"', '"shop"').replace('"<owner>/<repo>"', '"acme/shop"')
    text = text.replace("required_checks = []", 'required_checks = ["CI / test"]')
    settings.write_text(text, encoding="utf-8")
    return tmp_path


def _good_gh() -> FakeGh:
    """A GitHub where every setting the version needs is in place."""
    return FakeGh(
        variables={
            "HARNESS_OWNER": "acme",
            "VIDHI_AGENT_SLUG": "acme-team",
            "VIDHI_AGENT_APP_ID": "123456",
        },
        secrets=["CLAUDE_CODE_OAUTH_TOKEN", "VIDHI_AGENT_KEY", "SOMETHING_ELSE"],
        rulesets={7: good_ruleset((*REQUIRED_CHECKS, "CI / test")), 8: good_metrics_ruleset()},
        environments={"vidhi-metrics": good_environment()},
    )


def _installed() -> str:
    """The agent App check when the App acme-team is installed."""
    return "acme-team"


def _states(project: Path, gh: FakeGh, app=_installed) -> dict[str, str]:
    """Each GitHub check's name and state."""
    checks = github_checks(gh, load_project(project), app_slug=app)
    return {check.name: check.state for check in checks}


@pytest.mark.spec003_AC19
def test_everything_in_place_passes(project: Path) -> None:
    states = _states(project, _good_gh())
    assert set(states.values()) == {"ok"}, states
    assert set(states) == {
        "variable HARNESS_OWNER",
        "variable VIDHI_AGENT_SLUG",
        "variable VIDHI_AGENT_APP_ID",
        "secrets",
        "default branch protection",
        "required checks",
        "project checks",
        "agent App",
    }


@pytest.mark.spec003_AC19
def test_a_missing_variable_is_reported_missing(project: Path) -> None:
    gh = _good_gh()
    del gh.variables["VIDHI_AGENT_SLUG"]
    assert _states(project, gh)["variable VIDHI_AGENT_SLUG"] == "missing"


@pytest.mark.spec003_AC19
def test_a_bot_among_the_approvers_is_wrong(project: Path) -> None:
    gh = _good_gh()
    gh.variables["HARNESS_OWNER"] = "acme, acme-team[bot]"
    assert _states(project, gh)["variable HARNESS_OWNER"] == "wrong"


@pytest.mark.spec003_AC19
def test_no_ruleset_means_no_protection_and_no_required_checks(project: Path) -> None:
    gh = _good_gh()
    gh.rulesets = {}
    states = _states(project, gh)
    assert states["default branch protection"] == "missing"
    assert states["required checks"] == "missing"


@pytest.mark.spec003_AC19
def test_a_missing_required_check_is_named(project: Path) -> None:
    gh = _good_gh()
    gh.rulesets = {7: good_ruleset(("harness/walkthrough",))}
    checks = github_checks(gh, load_project(project), app_slug=_installed)
    (required,) = [check for check in checks if check.name == "required checks"]
    assert required.state == "missing"
    assert "test-guard / test-guard" in required.detail


@pytest.mark.spec003_AC19
def test_a_ruleset_others_may_bypass_does_not_count(project: Path) -> None:
    gh = _good_gh()
    ruleset = good_ruleset(REQUIRED_CHECKS)
    ruleset["bypass_actors"] = [
        *ADMIN_BYPASS,
        {"actor_id": 4, "actor_type": "RepositoryRole", "bypass_mode": "always"},
    ]
    gh.rulesets = {7: ruleset}
    assert _states(project, gh)["default branch protection"] == "wrong"


@pytest.mark.spec003_AC19
def test_secrets_are_reported_by_name_never_by_value(project: Path) -> None:
    gh = _good_gh()
    checks = github_checks(gh, load_project(project), app_slug=_installed)
    (secrets,) = [check for check in checks if check.name == "secrets"]
    assert "SOMETHING_ELSE" in secrets.detail
    assert not any(path.endswith("/public-key") for _, path, _ in gh.calls)


@pytest.mark.spec004_AC14
@pytest.mark.spec004_AC16
def test_the_review_secrets_missing_are_named(project: Path) -> None:
    gh = _good_gh()
    gh.secrets = ["SOMETHING_ELSE"]
    checks = github_checks(gh, load_project(project), app_slug=_installed)
    (secrets,) = [check for check in checks if check.name == "secrets"]
    assert secrets.state == "missing"
    assert "CLAUDE_CODE_OAUTH_TOKEN" in secrets.detail
    assert "VIDHI_AGENT_KEY" in secrets.detail


@pytest.mark.spec004_AC16
@pytest.mark.parametrize("value", ["my-app", "12a"])
def test_an_app_id_that_is_not_a_number_is_wrong(project: Path, value: str) -> None:
    gh = _good_gh()
    gh.variables["VIDHI_AGENT_APP_ID"] = value
    assert _states(project, gh)["variable VIDHI_AGENT_APP_ID"] == "wrong"


@pytest.mark.spec004_AC5
def test_the_off_switch_is_optional_and_not_checked_as_a_requirement(project: Path) -> None:
    states = _states(project, _good_gh())
    assert "variable VIDHI_AUTO_REVIEW" not in states


@pytest.mark.spec003_AC19
def test_an_app_installed_under_another_slug_is_wrong(project: Path) -> None:
    states = _states(project, _good_gh(), app=lambda: "other-app")
    assert states["agent App"] == "wrong"


@pytest.mark.spec003_AC20
def test_a_read_it_has_no_right_to_is_not_checked_and_not_passed(project: Path) -> None:
    gh = _good_gh()
    gh.refuse = {"GET repos/acme/shop/rulesets/7": "Must have admin rights (HTTP 403)"}
    checks = github_checks(gh, load_project(project), app_slug=_installed)
    (protection,) = [check for check in checks if check.name == "default branch protection"]
    assert protection.state == "not checked"
    assert "Must have admin rights" in protection.detail


@pytest.mark.spec003_AC20
def test_github_out_of_reach_leaves_every_check_not_checked(project: Path) -> None:
    gh = FakeGh(refuse={"GET .*": "error connecting to api.github.com"})
    states = _states(project, gh)
    assert {name: state for name, state in states.items() if name != "agent App"} == {
        "variable HARNESS_OWNER": "not checked",
        "variable VIDHI_AGENT_SLUG": "not checked",
        "variable VIDHI_AGENT_APP_ID": "not checked",
        "secrets": "not checked",
        "default branch protection": "not checked",
        "required checks": "not checked",
        "project checks": "not checked",
    }


@pytest.mark.spec003_AC20
def test_no_local_app_key_means_the_app_is_not_checked(project: Path) -> None:
    def no_key() -> str:
        raise AppCheckError("VIDHI_AGENT_KEY_FILE and VIDHI_AGENT_APP_ID are not set")

    assert _states(project, _good_gh(), app=no_key)["agent App"] == "not checked"


@pytest.mark.spec003_AC19
@pytest.mark.spec003_AC20
def test_the_command_exits_1_unless_every_check_is_ok(project: Path) -> None:
    outcome = diagnose(
        project,
        generic_dir=RULES,
        running_version="0.2.0",
        github=_good_gh(),
        app_slug=_installed,
    )
    assert outcome.code == 0, outcome.stderr
    assert "ok: required checks" in outcome.stdout
    gh = _good_gh()
    gh.refuse = {"GET repos/acme/shop/actions/secrets": "Not allowed (HTTP 403)"}
    outcome = diagnose(
        project,
        generic_dir=RULES,
        running_version="0.2.0",
        github=gh,
        app_slug=_installed,
    )
    assert outcome.code == 1
    assert "not checked: secrets" in outcome.stderr


@pytest.mark.spec003_AC20
def test_without_a_local_key_the_app_check_says_what_to_set(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from vidhi.config.wiring import local_app_slug

    monkeypatch.delenv("VIDHI_AGENT_KEY_FILE", raising=False)
    with pytest.raises(AppCheckError, match="VIDHI_AGENT_KEY_FILE"):
        local_app_slug("acme/shop")()
