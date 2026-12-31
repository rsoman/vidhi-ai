"""Creating the repository, publishing without secrets and opening the setup pull request."""

import shutil
from pathlib import Path

import pytest

from tests.setup_remote import RemoteGh, git
from tests.test_guided_setup import Script, World, identity, world
from vidhi.core.project import parse_project
from vidhi.services.github_settings import github_checks
from vidhi.services.metrics_settings import metrics_checks

KEY = "AKIA" + "ABCDEFGHIJKLMNOP"
SETTINGS = ".harness/project.toml"
ROOT = Path(__file__).resolve().parents[1]
# The fixtures of the guided run's tests are used here too.
__all__ = ["identity", "world"]


def new(tmp_path: Path, kind: str) -> World:
    """A project that is not on GitHub: an empty folder, or code with one commit."""
    world = World(tmp_path, start=kind)
    world.owner_adds_secrets()
    return world


def script(world: World, **more: str) -> Script:
    return Script(world.answers(**{"Name of the new": "notes-app", **more}))


@pytest.mark.spec078_AC1
@pytest.mark.spec078_AC11
def test_an_empty_folder_becomes_a_private_repository_with_the_harness_files(
    tmp_path: Path,
) -> None:
    world = new(tmp_path, "empty")
    asked = script(world)
    code, out = world.run(asked)
    assert code == 0, out
    assert world.gh.private and SETTINGS in world.gh.files()
    assert world.gh.opened == {}
    assert not [p for p in asked.prompts if p.startswith(("Stack", "Test folders"))]
    assert "chosen after the requirements" in out


@pytest.mark.spec078_AC12
def test_a_new_project_gets_a_default_test_image_and_settings_that_load(tmp_path: Path) -> None:
    world = new(tmp_path, "empty")
    world.run(script(world))
    project = parse_project(world.gh.show(SETTINGS), tmp_path)
    assert project.stack == () and project.test_image


@pytest.mark.spec078_AC2
@pytest.mark.spec078_AC3
def test_a_found_key_stops_the_push_and_is_never_shown(tmp_path: Path) -> None:
    world = new(tmp_path, "code")
    world.commit("settings.py", f"k = '{KEY}'\n")
    world.commit("settings.py", "k = ''\n")
    code, out = world.run(script(world, **{"type 'not live'": "keep"}))
    assert code == 0
    assert "Secret found: aws access token at settings.py line 1" in out and KEY not in out
    assert not world.gh.bare("ravi/notes-app").exists()


@pytest.mark.spec078_AC3
def test_confirming_the_one_finding_lets_the_push_go_on(tmp_path: Path) -> None:
    world = new(tmp_path, "code")
    world.commit("settings.py", f"k = '{KEY}'\n")
    world.run(script(world, **{"not live": "not live"}))
    assert "settings.py" in world.gh.files()


@pytest.mark.spec078_AC4
def test_the_push_says_what_goes_and_what_stays_and_needs_a_yes(tmp_path: Path) -> None:
    world = new(tmp_path, "code")
    git(world.root, "branch", "dev")
    (world.root / "draft.txt").write_text("x", "utf-8")
    seen: list[str] = []

    def ask(prompt: str) -> str:
        if "Do this?" in prompt:
            seen.append(prompt)
            return "n" if world.computer.launcher else "y"
        return script(world)(prompt)

    _, out = world.run(ask)
    assert "branch main, 1 commit" in out and "branch dev" in out and "1 uncommitted file" in out
    assert "cannot be taken back" in out
    assert not world.gh.bare("ravi/notes-app").exists()


@pytest.mark.spec078_AC5
def test_public_needs_its_own_yes(tmp_path: Path) -> None:
    world = new(tmp_path, "code")
    world.run(script(world, **{"private or public": "public", "anyone": "no"}))
    assert world.gh.private
    other = tmp_path / "other"
    other.mkdir()
    world = new(other, "code")
    _, out = world.run(script(world, **{"private or public": "public", "anyone": "yes"}))
    assert not world.gh.private and "every commit" in out


@pytest.mark.spec078_AC6
def test_a_refused_push_is_run_again_into_the_same_repository(tmp_path: Path) -> None:
    world = new(tmp_path, "code")
    world.push_fails = True
    code, out = world.run(script(world))
    assert code == 1 and "run" in out
    world.push_fails = False
    world.run(script(world))
    assert "app.py" in world.gh.files()
    assert len([c for c in world.gh.calls if c[:2] == ("POST", "user/repos")]) == 1


@pytest.mark.spec078_AC7
def test_a_remote_on_another_host_stops_before_any_change(tmp_path: Path) -> None:
    world = new(tmp_path, "code")
    git(world.root, "remote", "add", "origin", "git@gitlab.com:a/b.git")
    code, out = world.run(script(world))
    assert code == 1 and "gitlab.com" in out and "Only GitHub" in out
    assert not world.computer.launcher


@pytest.mark.spec078_AC8
def test_the_setup_pull_request_holds_only_setup_changes(world: World) -> None:
    (world.root / "app.py").write_text("changed\n", "utf-8")
    world.owner_adds_secrets()
    _, out = world.run()
    branch = world.gh.opened[1]
    changed = git(world.gh.bare("acme/shop"), "diff", "--name-only", f"main...{branch}").split()
    assert SETTINGS in changed and "app.py" not in changed
    assert (world.root / "app.py").read_text("utf-8") == "changed\n"
    assert not (world.root / ".harness").exists()
    assert "Review and merge the setup pull request" in out
    world.run()
    assert len(world.gh.opened) == 1


@pytest.mark.spec078_AC9
@pytest.mark.spec078_AC10
def test_a_private_repository_on_a_free_plan_can_stay_without_protection(world: World) -> None:
    refusal = "Upgrade to GitHub Pro or make this repository public"
    world.gh.private = True
    world.gh.refuse = {"GET repos/acme/shop/rulesets": refusal}
    world.gh.refuse["GET repos/acme/shop/rules/branches/main"] = refusal
    world.owner_adds_secrets()
    _, out = world.run(Script(world.answers(**{"public, private or paid": "private"})))
    assert "without the required checks" in out
    branch = world.gh.opened[1]
    assert 'branch_rules = "off"' in world.gh.show(SETTINGS, branch)
    assert not world.gh.rulesets


@pytest.mark.spec078_AC10
def test_the_health_check_notes_what_the_plan_leaves_out_and_does_not_fail(tmp_path: Path) -> None:
    gh = RemoteGh(folder=tmp_path, repository="acme/shop")
    refusal = "Upgrade to GitHub Pro or make this repository public"
    gh.refuse = {"GET repos/acme/shop/rulesets": refusal}
    gh.refuse["GET repos/acme/shop/rules/branches/main"] = refusal
    gh.create("acme/shop")
    settings = (ROOT / "project-template" / ".harness" / "project.toml").read_text("utf-8")
    settings = settings.replace("<owner>/<repo>", "acme/shop").replace("<short-project-id>", "shop")
    off = settings.replace("required_checks = []", 'required_checks = []\nbranch_rules = "off"')
    project = parse_project(off, tmp_path)
    checks = github_checks(gh, project, app_slug=lambda: "team-app") + metrics_checks(gh, project)
    noted = {check.name for check in checks if check.state == "note"}
    assert {"default branch protection", "required checks"} <= noted
    assert any("without the required checks" in check.detail for check in checks)
    assert not [c for c in checks if "rule" in c.name or "branch" in c.name if c.state != "note"]
    # Without the owner's choice it still counts as a problem.
    plain = github_checks(gh, parse_project(settings, tmp_path), app_slug=lambda: "team-app")
    assert not [check for check in plain if check.state == "note"]


@pytest.mark.spec078_AC5
def test_an_existing_public_repository_needs_the_yes_to_public(tmp_path: Path) -> None:
    world = new(tmp_path, "code")
    world.gh.create("ravi/notes-app")
    world.gh.private = False
    _, out = world.run(script(world, **{"anyone": "no"}))
    assert "every commit" in out
    assert not git(world.gh.bare("ravi/notes-app"), "for-each-ref")


@pytest.mark.spec078_AC2
def test_a_staged_file_that_is_now_ignored_is_not_published(tmp_path: Path) -> None:
    world = new(tmp_path, "code")
    fresh = world.root
    git(fresh, "update-ref", "-d", "HEAD")
    (fresh / "private.txt").write_text("mine", "utf-8")
    git(fresh, "add", "-A")
    (fresh / ".gitignore").write_text("private.txt\n", "utf-8")
    world.run(script(world))
    assert "app.py" in world.gh.files() and "private.txt" not in world.gh.files()


@pytest.mark.spec078_AC8
def test_ignored_harness_folders_are_still_in_the_pull_request(world: World) -> None:
    (world.root / ".gitignore").write_text(".claude/\n.harness/\n", "utf-8")
    world.git("add", "-A")
    git(world.root, "commit", "-q", "-m", "ignore")
    git(world.root, "push", "-q", str(world.gh.bare("acme/shop")), "main")
    world.owner_adds_secrets()
    world.run()
    assert {SETTINGS, ".claude/settings.json"} <= set(world.gh.files(world.gh.opened[1]))


@pytest.mark.spec078_AC1
@pytest.mark.parametrize("remote", [False, True])
def test_a_folder_with_only_git_init_can_finish(tmp_path: Path, remote: bool) -> None:
    world = new(tmp_path, "empty")
    git(world.root, "init", "-q", "-b", "main")
    if remote:
        world.gh.create("ravi/notes-app")
        world.gh.private = True
        world.gh.repository = "ravi/notes-app"
        git(world.root, "remote", "add", "origin", "https://github.com/ravi/notes-app.git")
    world.run(script(world))
    assert SETTINGS in world.gh.files()


@pytest.mark.spec078_AC2
def test_code_in_a_folder_without_git_gets_pushed(tmp_path: Path) -> None:
    world = new(tmp_path, "code")
    shutil.rmtree(world.root / ".git")
    code, out = world.run(script(world))
    assert code == 0, out
    assert "app.py" in world.gh.files()


@pytest.mark.spec078_AC10
def test_choosing_private_for_a_new_project_is_recorded(tmp_path: Path) -> None:
    world = new(tmp_path, "empty")
    refusal = "Upgrade to GitHub Pro or make this repository public"
    world.gh.refuse = {"GET repos/ravi/notes-app/rulesets": refusal}
    world.gh.refuse["GET repos/ravi/notes-app/rules/branches/main"] = refusal
    world.run(script(world, **{"public, private or paid": "private"}))
    assert 'branch_rules = "off"' in world.gh.show(SETTINGS)


@pytest.mark.spec078_AC6
def test_a_taken_name_is_not_left_in_the_settings(tmp_path: Path) -> None:
    world = new(tmp_path, "empty")
    world.gh.create("ravi/taken")
    other = tmp_path / "work"
    git(tmp_path, "clone", "-q", str(world.gh.bare("ravi/taken")), str(other))
    git(other, "commit", "-q", "--allow-empty", "-m", "x")
    git(other, "push", "-q", "origin", "HEAD:main")
    names = iter(["taken", "fresh"])
    base = script(world)
    world.run(lambda p: next(names, "fresh") if "Name of the new" in p else base(p))
    assert 'repository = "ravi/fresh"' in world.gh.show(SETTINGS)


@pytest.mark.spec078_AC2
def test_a_sign_in_without_the_workflow_permission_is_named(world: World) -> None:
    world.computer.status = "Logged in. Token scopes: 'repo', 'read:org'"
    _, out = world.run()
    assert "gh auth refresh -s workflow" in out


@pytest.mark.spec078_AC7
def test_a_remote_with_another_name_on_another_host_stops(tmp_path: Path) -> None:
    world = new(tmp_path, "code")
    git(world.root, "remote", "add", "gitlab", "git@gitlab.com:a/b.git")
    code, out = world.run(script(world))
    assert code == 1 and "gitlab.com" in out
