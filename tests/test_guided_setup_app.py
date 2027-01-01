"""The guided setup's agent App: create one, or use the one you have, keep its key and check that
it is installed. GitHub and the computer are pretended."""

from pathlib import Path

import pytest

from tests.fake_apps import PEM
from tests.test_guided_setup import Script, World, identity
from vidhi.core.agent_app import PERMISSIONS, manifest
from vidhi.core.guided_setup import State
from vidhi.services.guided_setup import Status, StepView, apply, status

__all__ = ["identity"]

GUIDE = Path(__file__).resolve().parents[1] / "docs" / "setup-guide.md"
APP = "agent-app"
INSTALLED = "app-installed"


@pytest.fixture
def world(tmp_path: Path) -> World:
    found = World(tmp_path)
    found.computer.launcher = True
    found.gh.login = "ravi"
    found.gh.owner_type = "Organization"
    found.owner_adds_secrets()
    return found


def _to(world: World, step_id: str, answers: dict[str, str] | None = None) -> Status:
    """Make every change before the step, and return where setup is then."""
    answers = answers if answers is not None else {}
    answers.setdefault("approvers", "ravi")
    now = status(world.context(), answers)
    for _ in range(30):
        step = now.step
        if step is None or step.id == step_id:
            return now
        if step.state is State.ASK:
            answers |= {q.key: q.default or "" for q in step.questions if q.key not in answers}
            now = status(world.context(), answers)
        else:
            assert step.state is State.CAN_DO, step.text
            now = apply(world.context(), step.id, step.code, answers)
    raise AssertionError(f"never reached {step_id}")


def _step(world: World, step_id: str, answers: dict[str, str]) -> StepView:
    now = _to(world, step_id, answers)
    assert now.step and now.step.id == step_id, now.summary
    return now.step


def _do(world: World, step: StepView, answers: dict[str, str]) -> Status:
    assert step.state is State.CAN_DO, step.text
    return apply(world.context(), step.id, step.code, answers)


def _has_app(world: World, app_id: str = "123456") -> None:
    world.computer.variables |= {
        "VIDHI_AGENT_KEY_FILE": str(world.key),
        "VIDHI_AGENT_APP_ID": app_id,
    }


def _nothing_saved(world: World) -> None:
    assert not (world.computer.home / ".vidhi").exists()
    assert "VIDHI_AGENT_APP_ID" not in world.gh.variables
    assert "VIDHI_AGENT_KEY_FILE" not in world.computer.variables


@pytest.mark.spec079_AC1
def test_with_no_app_anywhere_the_owner_only_confirms(world: World) -> None:
    answers: dict[str, str] = {"agent_app": "create"}
    step = _step(world, APP, answers)
    assert step.state is State.CAN_DO and not world.apps.created
    for shown in ("acme", "VIDHI_AGENT_APP_ID", "VIDHI_AGENT_SLUG", "VIDHI_AGENT_KEY_FILE"):
        assert shown in step.text
    assert str(world.computer.home / ".vidhi") in step.text
    after = _do(world, step, answers)
    assert not after.failed, after.message
    sent, organization = world.apps.created[0]
    assert organization == "acme" and sent["default_permissions"] == PERMISSIONS


@pytest.mark.spec079_AC1
def test_creating_is_what_enter_picks(world: World) -> None:
    step = _step(world, APP, {})
    assert step.state is State.ASK and step.questions[0].default == "create"


@pytest.mark.spec079_AC2
def test_the_filled_in_app_asks_for_exactly_what_the_guide_lists() -> None:
    part = GUIDE.read_text("utf-8").split("Repository permissions:")[1].split("5. ")[0]
    wanted = {
        "Contents": ("contents", "write"),
        "Issues": ("issues", "write"),
        "Pull requests": ("pull_requests", "write"),
        "Checks": ("checks", "read"),
        "Actions": ("actions", "read"),
        "Metadata": ("metadata", "read"),
    }
    assert dict(wanted.values()) == PERMISSIONS
    assert all(label in part for label in wanted)
    sent = manifest("acme-vidhi", "https://github.com/acme/shop", "http://127.0.0.1:1/done")
    assert sent["public"] is False and "hook_attributes" not in sent
    assert "default_events" not in sent


@pytest.mark.spec079_AC3
def test_the_key_is_saved_outside_the_project_and_never_shown(world: World) -> None:
    world.owner_adds_secrets()
    code, out = world.run(Script(world.answers(**{"create/have": "create"})))
    key = world.computer.key_path(777)
    assert code == 0, out
    assert key.read_text("utf-8") == PEM and not key.is_relative_to(world.root)
    assert world.computer.variables["VIDHI_AGENT_KEY_FILE"] == str(key)
    assert world.computer.variables["VIDHI_AGENT_APP_ID"] == "777"
    assert world.gh.variables["VIDHI_AGENT_APP_ID"] == "777"
    assert world.gh.variables["VIDHI_AGENT_SLUG"] == "team-app"
    assert "made-by-github" not in out


@pytest.mark.spec079_AC4
def test_the_install_page_is_offered_until_the_app_is_installed(world: World) -> None:
    _has_app(world)
    world.installed = False
    answers = {"use_app": "yes"}
    step = _step(world, INSTALLED, answers)
    page = "https://github.com/apps/team-app/installations/new"
    assert step.state is State.OWNER and page == step.page
    assert "Agent App team-app is not installed on acme/shop" in step.text
    world.installed = True
    assert _to(world, "nothing", answers).step is None or INSTALLED not in str(
        _to(world, "nothing", answers).step
    )


@pytest.mark.spec079_AC4
def test_the_terminal_opens_the_page_only_on_a_yes(world: World) -> None:
    _has_app(world)
    world.installed = False
    world.run(Script(world.answers(**{"Open ": "y", "Press Enter when done": "q"})))
    assert world.computer.opened_pages[0].endswith("/apps/team-app/installations/new")


@pytest.mark.spec079_AC5
def test_an_app_on_the_computer_is_offered_for_the_project(world: World) -> None:
    _has_app(world)
    step = _step(world, APP, {})
    assert "You have the agent App team-app. Use it for this project?" in step.text
    assert step.state is State.ASK and step.questions[0].default == "yes"
    answers = {"use_app": "yes"}
    shown = _step(world, APP, answers)
    after = _do(world, shown, answers)
    assert not after.failed and not world.apps.created
    assert world.gh.variables["VIDHI_AGENT_APP_ID"] == "123456"


@pytest.mark.spec079_AC6
def test_a_missing_permission_is_named_and_holds_the_run(world: World) -> None:
    _has_app(world)
    del world.apps.permissions["issues"]
    world.apps.permissions["checks"] = "none"
    step = _step(world, INSTALLED, {"use_app": "yes"})
    assert step.state is State.OWNER
    assert "Agent App team-app lacks: Issues (read and write), Checks (read)." in step.text
    assert "/settings/apps/team-app/permissions" in step.page


@pytest.mark.spec079_AC7
@pytest.mark.parametrize("why", ["GitHub did not answer in time.", "You stopped."])
def test_an_app_that_is_not_created_saves_nothing_and_gives_the_values(
    world: World, why: str
) -> None:
    world.apps.failure = why
    answers: dict[str, str] = {"agent_app": "create"}
    after = _do(world, _step(world, APP, answers), answers)
    assert after.failed and "The agent App was not created. Nothing was saved." in after.message
    assert why in after.message
    for value in ("Contents: read and write", "Only on this account", "Webhook"):
        assert value in after.message
    _nothing_saved(world)


@pytest.mark.spec079_AC8
def test_a_saved_key_is_checked_and_a_refused_one_is_named(world: World) -> None:
    _has_app(world)
    answers = {"use_app": "yes"}
    _to(world, INSTALLED, answers)
    now = _to(world, "nothing", answers)
    assert "agent App key" in now.done and not world.apps.created
    world.apps.refused = {"123456"}
    step = _step(world, APP, {})
    assert step.state is State.OWNER
    assert "GitHub refused the saved key of team-app" in step.text
    assert str(world.computer.key_path(123456)) in step.text
    assert "/settings/apps/team-app" in step.page


@pytest.mark.spec079_AC8
def test_a_new_key_saved_where_it_was_asked_is_used(world: World) -> None:
    _has_app(world)
    world.gh.variables |= {"VIDHI_AGENT_APP_ID": "123456", "VIDHI_AGENT_SLUG": "team-app"}
    world.key.write_text("old", "utf-8")
    world.computer.save_key(123456, PEM)
    answers: dict[str, str] = {}
    after = _do(world, _step(world, APP, answers), answers)
    assert not after.failed
    saved = world.computer.variables["VIDHI_AGENT_KEY_FILE"]
    assert saved == str(world.computer.key_path(123456))


@pytest.mark.spec079_AC9
def test_the_computers_app_is_replaced_only_on_a_separate_yes(world: World) -> None:
    _has_app(world)
    answers = {"use_app": "no"}
    step = _step(world, APP, answers)
    assert step.state is State.CAN_DO
    for said in ("Your other projects on this computer will use the new App", "stop working"):
        assert said in step.text
    assert not world.apps.created and world.computer.variables["VIDHI_AGENT_APP_ID"] == "123456"
    _do(world, step, answers)
    assert world.computer.variables["VIDHI_AGENT_APP_ID"] == "777"


@pytest.mark.spec079_AC9
def test_an_app_of_another_account_is_not_offered(world: World) -> None:
    _has_app(world)
    world.apps.owner = "someone-else"
    step = _step(world, APP, {})
    assert step.state is State.CAN_DO
    assert "someone-else" in step.text and "stop working" in step.text
    assert not world.apps.created


@pytest.mark.spec079_AC10
@pytest.mark.parametrize("other", [False, True])
def test_a_project_with_an_app_and_no_key_here_creates_nothing(world: World, other: bool) -> None:
    world.gh.variables |= {"VIDHI_AGENT_APP_ID": "555", "VIDHI_AGENT_SLUG": "their-app"}
    if other:
        _has_app(world)
    step = _step(world, APP, {"agent_app": "create"})
    assert step.state is State.OWNER and not world.apps.created
    assert "This project uses the agent App their-app and this computer has no key" in step.text
    assert str(world.computer.key_path(555)) in step.text
    assert step.page == "https://github.com/organizations/acme/settings/apps/their-app"


@pytest.mark.spec079_AC10
def test_variables_that_cannot_be_read_create_nothing(world: World) -> None:
    world.gh.refuse = {"GET repos/acme/shop/actions/variables/VIDHI_AGENT_APP_ID": "Forbidden"}
    step = _step(world, APP, {"agent_app": "create"})
    assert step.state is State.OWNER and "Forbidden" in step.text
    assert not world.apps.created


@pytest.mark.spec079_AC1
def test_an_app_for_another_persons_account_is_not_created(world: World) -> None:
    world.gh.owner_type = "User"
    step = _step(world, APP, {"agent_app": "create"})
    assert step.state is State.OWNER and "sign in" in step.text.lower()
    assert not world.apps.created


@pytest.mark.spec079_AC3
def test_a_refused_variable_says_the_app_is_saved(world: World) -> None:
    world.gh.refuse = {"POST repos/acme/shop/actions/variables": "Resource not accessible"}
    answers: dict[str, str] = {"agent_app": "create"}
    after = _do(world, _step(world, APP, answers), answers)
    assert (
        after.failed and "team-app" in after.message and "Resource not accessible" in after.message
    )
    assert world.computer.variables["VIDHI_AGENT_APP_ID"] == "777"


@pytest.mark.spec079_AC9
def test_a_computer_that_cannot_save_still_finds_the_app_again(world: World) -> None:
    def refuse(name: str, value: str) -> None:
        if name != "HARNESS_OWNER":
            raise OSError("your shell is fish")

    world.computer.set_variable = refuse
    answers: dict[str, str] = {"agent_app": "create"}
    after = _do(world, _step(world, APP, answers), answers)
    assert after.failed
    for name in ("VIDHI_AGENT_KEY_FILE", "VIDHI_AGENT_APP_ID"):
        assert name in after.message
    assert world.gh.variables["VIDHI_AGENT_APP_ID"] == "777"
    again = _step(world, APP, {"agent_app": "create"})
    assert "Create" not in again.text and len(world.apps.created) == 1


@pytest.mark.spec079_AC8
def test_a_new_key_is_found_after_the_computers_key_is_refused(world: World) -> None:
    _has_app(world)
    world.key.write_text("revoked", "utf-8")
    world.key.write_text("-----BEGIN RSA PRIVATE KEY-----\nold\n", "utf-8")
    world.apps.refused_keys = {"old"}
    step = _step(world, APP, {})
    assert step.state is State.OWNER and "refused" in step.text
    world.computer.save_key(123456, PEM)
    now = _step(world, APP, {"use_app": "yes"})
    assert now.state is State.CAN_DO
    assert str(world.computer.key_path(123456)) in now.text


@pytest.mark.spec079_AC9
def test_taking_the_projects_app_over_another_one_gets_the_warning(world: World) -> None:
    _has_app(world)
    world.gh.variables |= {"VIDHI_AGENT_APP_ID": "555", "VIDHI_AGENT_SLUG": "team-app"}
    world.computer.save_key(555, PEM)
    step = _step(world, APP, {})
    assert step.state is State.CAN_DO and "stop working from this computer" in step.text


@pytest.mark.spec079_AC9
def test_saved_values_that_cannot_be_used_are_not_replaced_silently(world: World) -> None:
    _has_app(world)
    world.key.unlink()
    step = _step(world, APP, {"agent_app": "create"})
    assert step.state is State.CAN_DO and "stop working from this computer" in step.text


@pytest.mark.spec079_AC4
def test_an_app_of_another_account_is_never_set_on_the_project(world: World) -> None:
    world.apps.owner = "someone-else"
    answers: dict[str, str] = {"agent_app": "create"}
    after = _do(world, _step(world, APP, answers), answers)
    assert after.failed and "someone-else" in after.message
    assert "VIDHI_AGENT_APP_ID" not in world.gh.variables
    assert "VIDHI_AGENT_APP_ID" not in world.computer.variables
    given = {"key_file": str(world.key), "app_id": "123456"}
    step = _step(world, APP, given)
    assert step.state is State.OWNER and "someone-else" in step.text


@pytest.mark.spec079_AC6
def test_a_missing_permission_says_where_to_accept_it(world: World) -> None:
    _has_app(world)
    del world.apps.permissions["issues"]
    step = _step(world, INSTALLED, {"use_app": "yes"})
    assert "https://github.com/organizations/acme/settings/installations" in step.text


@pytest.mark.spec079_AC7
def test_the_manual_steps_say_how_to_hand_the_app_back(world: World) -> None:
    world.apps.failure = "GitHub did not answer in time."
    answers: dict[str, str] = {"agent_app": "create"}
    after = _do(world, _step(world, APP, answers), answers)
    for said in ("acme-vidhi", "https://github.com/acme/shop", "VIDHI_AGENT_KEY_FILE", "step-3"):
        assert said in after.message
