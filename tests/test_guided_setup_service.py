"""The service behind `vidhi init`: the operations both the terminal and the chat call."""

from pathlib import Path
from typing import Any

import pytest

from tests.test_guided_setup import DIGEST, Script, World
from vidhi.core.guided_setup import State
from vidhi.services.guided_setup import apply, run_command, status


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


def _given(world: World) -> dict[str, str]:
    return {"key_file": str(world.key), "app_id": "123456", "approvers": "ravi"}


def _to_settings(world: World) -> dict[str, str]:
    """Make every change up to the settings on GitHub, and return the answers used."""
    answers = _given(world)
    now = status(world.context(), answers)
    for _ in range(20):
        step = now.step
        assert step, now.summary
        if step.id == "github-settings":
            return answers
        if step.state is State.ASK:
            answers |= {q.key: q.default or "" for q in step.questions}
            now = status(world.context(), answers)
        else:
            now = apply(world.context(), step.id, step.code, answers)
    raise AssertionError("never reached the settings on GitHub")


@pytest.mark.spec077_AC1
@pytest.mark.spec077_AC3
def test_status_names_the_step_and_changes_nothing(world: World) -> None:
    now = status(world.context(), {})
    assert now.step and now.step.id == "command" and now.step.code
    assert not world.computer.launcher


@pytest.mark.spec077_AC3
def test_apply_makes_only_what_was_shown(world: World) -> None:
    shown = status(world.context(), {}).step
    assert shown
    refused = apply(world.context(), shown.id, "0000", {})
    assert refused.failed and "Nothing changed" in refused.message
    assert not world.computer.launcher
    after = apply(world.context(), shown.id, shown.code, {})
    assert not after.failed and world.computer.launcher
    assert after.step and after.step.id != shown.id


@pytest.mark.spec077_AC5
def test_a_change_that_does_not_take_is_reported(world: World) -> None:
    world.computer.write_launcher = lambda version: "Wrote vidhi."
    shown = status(world.context(), {}).step
    assert shown
    after = apply(world.context(), shown.id, shown.code, {})
    assert after.failed and "did not take" in after.message


@pytest.mark.spec077_AC7
def test_only_the_command_of_the_current_step_is_run(world: World) -> None:
    world.computer.github_signed_in = False
    world.computer.launcher = True
    step = status(world.context(), {}).step
    assert step and step.command == ("gh", "auth", "login")
    run_command(world.context(), "files", {})
    assert step.command not in world.computer.ran
    run_command(world.context(), step.id, {})
    assert step.command in world.computer.ran


@pytest.mark.spec077_AC3
def test_the_settings_on_github_are_shown_together_and_need_one_yes(world: World) -> None:
    world.owner_adds_secrets()
    world.gh.labels = []
    asked = Script(world.answers())
    _, out = world.run(asked)
    shown = out.split("\nGitHub settings\n")[1].split("Set: ")[0]
    for name in ("HARNESS_OWNER", "VIDHI_AGENT_SLUG", "ruleset", "label"):
        assert name in shown
    assert out.count("\nGitHub settings\n") == 1
    assert world.gh.rulesets and world.gh.variables["VIDHI_AGENT_SLUG"] == "team-app"


@pytest.mark.spec077_AC5
def test_a_refused_setting_says_what_was_already_set(world: World) -> None:
    answers = _to_settings(world)
    world.gh.refuse = {"POST repos/acme/shop/rulesets": "Resource not accessible"}
    shown = status(world.context(), answers).step
    assert shown
    after = apply(world.context(), shown.id, shown.code, answers)
    assert after.failed
    assert "Set: " in after.message and "HARNESS_OWNER" in after.message
    assert "Resource not accessible" in after.message


@pytest.mark.spec077_AC5
def test_next_is_the_merge_while_the_setup_pull_request_is_open(world: World) -> None:
    world.owner_adds_secrets()
    world.run()
    world.gh.pulls = {7: [".harness/project.toml"]}
    now = status(world.context(), {})
    assert not now.step, now.step
    assert "Next: review and merge the setup pull request" in now.summary
    assert "open an issue" not in now.summary and "harness-step onboard" not in now.summary


@pytest.mark.spec077_AC5
def test_a_setting_that_only_now_shows_is_not_called_a_change_that_failed(world: World) -> None:
    answers = _to_settings(world)
    world.gh.labels = []
    world.gh.refuse = {r"GET repos/acme/shop/labels\?.*": "Bad Gateway (HTTP 502)"}
    real = world.gh.api

    def read_the_labels_after_a_write(method: str, path: str, body: Any = None) -> Any:
        if method != "GET":
            world.gh.refuse = {}
        return real(method, path, body)

    world.gh.api = read_the_labels_after_a_write
    shown = status(world.context(), answers).step
    assert shown
    after = apply(world.context(), shown.id, shown.code, answers)
    assert not after.failed, after.message


@pytest.mark.spec077_AC3
def test_the_terminal_shows_a_step_again_when_it_changed_before_the_yes(world: World) -> None:
    world.owner_adds_secrets()
    base = Script(world.answers())
    changed: list[bool] = []

    def ask(prompt: str) -> str:
        # The image is named just before the settings on GitHub are shown.
        settings = world.root / ".harness" / "project.toml"
        ready = settings.is_file() and DIGEST in settings.read_text("utf-8")
        if "Do this?" in prompt and ready and not changed:
            changed.append(True)
            world.gh.variables["VIDHI_AGENT_SLUG"] = "team-app"
        return base(prompt)

    code, out = world.run(ask)
    assert changed
    assert code == 0, out
    assert "this is not what was shown" in out and world.gh.rulesets


@pytest.mark.spec077_AC12
def test_stopping_among_the_settings_says_what_was_set(world: World) -> None:
    world.owner_adds_secrets()
    real = world.gh.api

    def stop_at_the_ruleset(method: str, path: str, body: Any = None) -> Any:
        if method == "POST" and path.endswith("/rulesets"):
            raise KeyboardInterrupt
        return real(method, path, body)

    world.gh.api = stop_at_the_ruleset
    code, out = world.run()
    assert code == 0 and "Stopped." in out
    assert "Set before you stopped: " in out and "HARNESS_OWNER" in out.split("Set before")[1]
