"""A yes counts for exactly what was shown: the files of a first commit, and the commit the setup
pull request is built on."""

import shutil
from pathlib import Path

import pytest

from tests.setup_remote import git
from tests.test_guided_setup import World, identity
from vidhi.core.guided_setup import State
from vidhi.services.guided_setup import Status, StepView, apply, status


def _reach(world: World, step_id: str) -> tuple[dict[str, str], StepView]:
    """Make every change before the step, and return the answers and the step as shown."""
    answers = {
        "key_file": str(world.key),
        "app_id": "123456",
        "approvers": "ravi",
        "name": "notes-app",
        "visibility": "private",
    }
    now: Status = status(world.context(), answers)
    for _ in range(30):
        step = now.step
        assert step, now.summary
        if step.id == step_id and step.state is State.CAN_DO:
            return answers, step
        if step.state is State.ASK:
            answers |= {q.key: q.default or "" for q in step.questions if q.key not in answers}
            now = status(world.context(), answers)
        else:
            assert step.state is State.CAN_DO, step.text
            now = apply(world.context(), step.id, step.code, answers)
    raise AssertionError(f"never reached {step_id}")


__all__ = ["identity"]


@pytest.mark.spec078_AC2
def test_a_file_changed_after_the_first_commit_was_shown_stops_the_push(tmp_path: Path) -> None:
    world = World(tmp_path, start="code")
    shutil.rmtree(world.root / ".git")
    answers, shown = _reach(world, "publish")
    (world.root / "app.py").write_text("print('changed')\n", "utf-8")
    after = apply(world.context(), shown.id, shown.code, answers)
    assert after.changed, after.message
    assert not world.gh.bare("ravi/notes-app").exists()


@pytest.mark.spec078_AC8
def test_a_default_branch_that_moved_stops_the_setup_pull_request(tmp_path: Path) -> None:
    world = World(tmp_path)
    answers, shown = _reach(world, "setup-pull-request")
    bare = world.gh.bare("acme/shop")
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", str(bare), str(other))
    (other / "new.py").write_text("x\n", "utf-8")
    git(other, "add", "-A")
    git(other, "commit", "-q", "-m", "someone else")
    git(other, "push", "-q", "origin", "HEAD")
    after = apply(world.context(), shown.id, shown.code, answers)
    assert after.changed, after.message
    assert world.gh.opened == {}
