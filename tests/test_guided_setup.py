"""The guided setup, `vidhi init`: the same steps in a terminal and in Claude Code.

Each test runs the command on a real Git repository in a temp folder, with a pretend computer and a
pretend GitHub, so no program is installed, signed in or changed for real.
"""

import io
import json
import subprocess
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import pytest

from tests.fake_apps import FakeApps
from tests.setup_remote import RemoteGh, git
from vidhi.adapters.github_cli import AppCheckError
from vidhi.cli.guided_setup import run
from vidhi.cli.hook import run_event
from vidhi.services.guided_setup import Context

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.3.0"
DIGEST = "python:3.13@sha256:" + "a" * 64
PRINTS_A_SECRET = ("setup-token", "auth token")


class FakeComputer:
    """A computer whose tools, sign-in and settings a test chooses; it records what was run."""

    def __init__(self, system: str = "Linux") -> None:
        self.system = system
        self.tools: dict[str, str | None] = {
            "git": "2.50.0",
            "gh": "2.80.0",
            "claude": "2.1.358",
            "uv": "0.9.0",
        }
        self.github_signed_in = True
        self.status = "Logged in."
        self.variables: dict[str, str] = {}
        self.launcher = False
        self.ran: list[tuple[str, ...]] = []
        self.home = Path("/nowhere")
        self.opened_pages: list[str] = []
        self.browser = True

    def key_path(self, app_id: int) -> Path:
        return self.home / ".vidhi" / f"agent-app-{app_id}.pem"

    def save_key(self, app_id: int, pem: str) -> Path:
        path = self.key_path(app_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(pem, "utf-8")
        return path

    def open_page(self, url: str) -> bool:
        self.opened_pages.append(url)
        return self.browser

    def version(self, tool: str) -> str | None:
        return self.tools[tool]

    def succeeds(self, command: tuple[str, ...]) -> bool:
        self.ran.append(command)
        return self.github_signed_in

    def output(self, command: tuple[str, ...]) -> str | None:
        self.ran.append(command)
        return self.status if self.github_signed_in else None

    def run_in_terminal(self, command: tuple[str, ...]) -> None:
        self.ran.append(command)
        self.github_signed_in = True

    def variable(self, name: str) -> str:
        return self.variables.get(name, "")

    def set_variable(self, name: str, value: str) -> None:
        self.variables[name] = value

    def has_launcher(self) -> bool:
        return self.launcher

    def write_launcher(self, version: str) -> str:
        self.launcher = True
        return "Wrote vidhi."


class Script:
    """Typed answers by a part of the prompt (the longest wins), else Enter. Stops after many
    questions, so a test that goes in circles fails instead of hanging."""

    def __init__(self, answers: dict[str, str] | None = None) -> None:
        self.answers = answers or {}
        self.prompts: list[str] = []

    def __call__(self, prompt: str) -> str:
        self.prompts.append(prompt)
        assert len(self.prompts) < 60, f"going in circles at {prompt}"
        keys = sorted((key for key in self.answers if key in prompt), key=len, reverse=True)
        return self.answers[keys[0]] if keys else ""


class World:
    """One project, computer and GitHub, and the command run on them."""

    def __init__(self, tmp_path: Path, *, code: bool = True, start: str = "github") -> None:
        """start: "github" (the code is pushed), "code" (not on GitHub) or "empty"."""
        self.root = tmp_path / "shop"
        self.root.mkdir()
        self.gh = RemoteGh(folder=tmp_path, repository="acme/shop", private=False)
        self.push_fails = False
        if start != "empty":
            git(self.root, "init", "-q", "-b", "main")
            if code:
                (self.root / "pyproject.toml").write_text('[project]\nname = "shop"\n', "utf-8")
                (self.root / "app.py").write_text("print('x')\n", "utf-8")
            else:
                (self.root / "README.md").write_text("shop\n", "utf-8")
            self.git("add", "-A")
            git(self.root, "commit", "-q", "-m", "start")
        if start == "github":
            self.gh.create("acme/shop")
            git(self.root, "push", "-q", str(self.gh.bare("acme/shop")), "main")
            self.git("remote", "add", "origin", "https://github.com/acme/shop.git")
        self.key = tmp_path / "team.pem"
        self.key.write_text("-----BEGIN RSA PRIVATE KEY-----\nabc\n", "utf-8")
        self.computer = FakeComputer()
        self.computer.home = tmp_path / "home"
        self.apps = FakeApps(lambda: self.gh.repository.split("/")[0])
        self.claude_problem = ""

    def commit(self, name: str, text: str) -> None:
        (self.root / name).write_text(text, "utf-8")
        self.git("add", "-A")
        git(self.root, "commit", "-q", "-m", "change")

    def remote_url(self, repository: str) -> str:
        return str(self.gh.folder / "nowhere") if self.push_fails else str(self.gh.bare(repository))

    def merge(self) -> None:
        """Merge the setup pull request, as the owner would."""
        branch = self.gh.opened[1]
        git(self.gh.bare("acme/shop"), "update-ref", "refs/heads/main", f"refs/heads/{branch}")

    def settings(self) -> str:
        """The settings on the setup pull request's branch."""
        return self.gh.show(".harness/project.toml", self.gh.opened[1])

    def git(self, *args: str) -> None:
        subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True)

    @property
    def installed(self) -> bool:
        return self.apps.installed

    @installed.setter
    def installed(self, value: bool) -> None:
        self.apps.installed = value

    def app_slug(self, repository: str, environ: Mapping[str, str]) -> str:
        if not self.installed or not environ.get("VIDHI_AGENT_APP_ID"):
            raise AppCheckError(f"The agent App is not installed on {repository}.")
        return "team-app"

    def images(self, root: Path, image: str) -> str:
        if image != "none":
            settings = root / ".harness" / "project.toml"
            text = settings.read_text("utf-8")
            settings.write_text(
                text.replace("[tests]\n", f'[tests]\nimage = "{DIGEST}"\n'), "utf-8"
            )
        return ""

    def context(self) -> Context:
        return Context(
            root=self.root,
            gh=self.gh,
            computer=self.computer,
            environ={},
            version=VERSION,
            template_dir=ROOT / "project-template",
            rules_dir=ROOT / "rules",
            claude_problem=lambda: self.claude_problem,
            app_slug=self.app_slug,
            apps=self.apps,
            images=self.images,
            remote_url=self.remote_url,
        )

    def run(self, script: Callable[[str], str] | None = None, *args: str) -> tuple[int, str]:
        out = io.StringIO()
        script = script or Script(self.answers())
        code = run(list(args), context=self.context(), out=out, ask=script)
        return code, out.getvalue()

    def answers(self, **more: str) -> dict[str, str]:
        """Yes to every change, the App's facts, and stop at the first thing only the owner can
        do."""
        return {
            "Do this?": "y",
            "create/have": "have",
            "key file": str(self.key),
            "App ID": "123456",
            "Press Enter when done": "q",
            "Run `": "n",
            **more,
        }

    def chat(self, *args: str) -> dict[str, Any]:
        code, out = self.run(Script(), "--chat", *args)
        assert code == 0, out
        return json.loads(out)

    def owner_adds_secrets(self) -> None:
        self.gh.secrets = ["VIDHI_AGENT_KEY", "CLAUDE_CODE_OAUTH_TOKEN"]

    def files(self) -> set[str]:
        return {
            p.relative_to(self.root).as_posix()
            for p in self.root.rglob("*")
            if p.is_file() and ".git" not in p.parts
        }


@pytest.fixture(autouse=True)
def identity(monkeypatch: pytest.MonkeyPatch) -> None:
    """A Git identity, as a real computer has one."""
    for who in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{who}_NAME", "t")
        monkeypatch.setenv(f"GIT_{who}_EMAIL", "t@example.com")


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


@pytest.mark.spec077_AC1
def test_a_whole_run_in_the_terminal_ends_with_what_is_left(world: World) -> None:
    world.owner_adds_secrets()
    code, out = world.run()
    assert code == 0, out
    assert ".harness/project.toml" in world.gh.files(world.gh.opened[1])
    assert world.gh.variables["VIDHI_AGENT_APP_ID"] == "123456"
    assert world.gh.variables["VIDHI_AGENT_SLUG"] == "team-app"
    assert world.gh.variables["HARNESS_OWNER"] == "ravi"
    assert world.gh.rulesets


@pytest.mark.spec077_AC1
def test_the_chat_way_makes_the_same_changes_in_the_same_order(tmp_path: Path) -> None:
    for name in ("a", "b"):
        (tmp_path / name).mkdir()
    terminal, chat = World(tmp_path / "a"), World(tmp_path / "b")
    for world in (terminal, chat):
        world.owner_adds_secrets()
    terminal.run()
    given = [f"--answer=key_file={chat.key}", "--answer=app_id=123456"]
    state = chat.chat(*given)
    for _ in range(40):
        if not state["step"] or state["step"]["state"] not in ("can_do", "ask"):
            break
        step = state["step"]
        if step["state"] == "ask":
            given += [
                f"--answer={q['key']}={q['default']}" for q in step["questions"] if q["default"]
            ]
            state = chat.chat(*given)
            continue
        state = chat.chat(*given, "--apply", step["id"], "--code", step["code"], "--yes")
    writes = [[c[:2] for c in w.gh.calls if c[0] != "GET"] for w in (terminal, chat)]
    assert writes[0] == writes[1]
    assert terminal.files() == chat.files()


@pytest.mark.spec077_AC1
def test_the_hook_lets_the_owner_start_it_and_refuses_a_team_member(tmp_path: Path) -> None:
    event = json.dumps({"hook_event_name": "UserPromptExpansion", "command_name": "vidhi:init"})
    codes = [
        run_event(
            io.StringIO(event),
            io.StringIO(),
            io.StringIO(),
            role=role,
            project_dir=tmp_path,
            rules_dir=None,
        )
        for role in (None, "engineer")
    ]
    assert codes == [0, 2]


@pytest.mark.spec077_AC2
def test_running_again_skips_what_is_done_and_saves_no_progress(world: World) -> None:
    world.installed = False
    world.run()
    before = world.files()
    world.installed = True
    _, out = world.run()
    assert "Done: agent App key." in out
    assert world.files() >= before
    assert not [name for name in world.files() if "progress" in name or "guided" in name]


@pytest.mark.spec077_AC2
def test_another_harness_version_changes_nothing(world: World) -> None:
    world.owner_adds_secrets()
    world.run()
    settings = world.root / ".harness" / "project.toml"
    settings.parent.mkdir()
    settings.write_text(world.settings().replace(VERSION, "0.2.0"), "utf-8")
    world.gh.calls.clear()
    code, out = world.run()
    assert code == 1
    assert "0.2.0" in out and "harness-move" in out
    assert world.gh.calls == []


@pytest.mark.spec077_AC2
def test_an_open_setup_pull_request_is_named_not_opened_again(world: World) -> None:
    world.owner_adds_secrets()
    world.run()
    _, out = world.run()
    assert "Review and merge the setup pull request: https://github.com/acme/shop/pull/1" in out
    assert len(world.gh.opened) == 1


@pytest.mark.spec077_AC3
def test_a_no_stops_and_changes_nothing_more(world: World) -> None:
    code, out = world.run(Script(world.answers(**{"Do this?": "n"})))
    assert code == 0
    assert "Stopped." in out and "setup guide" in out
    assert not world.computer.launcher and not world.computer.variables


@pytest.mark.spec077_AC3
def test_a_yes_counts_only_for_what_was_shown(world: World) -> None:
    shown = world.chat()["step"]
    for args in (
        ("--apply", "setup-pull-request", "--code", shown["code"]),
        ("--apply", shown["id"], "--code", "0000"),
    ):
        world.chat(*args, "--yes")
        assert not world.computer.launcher
    world.chat("--apply", shown["id"], "--code", shown["code"])
    assert not world.computer.launcher
    world.chat("--apply", shown["id"], "--code", shown["code"], "--yes")
    assert world.computer.launcher


@pytest.mark.spec077_AC4
def test_an_owner_action_shows_the_command_or_page(world: World) -> None:
    _, out = world.run()
    assert "gh secret set VIDHI_AGENT_KEY" in out
    assert "Press Enter when done" not in out


@pytest.mark.spec077_AC5
def test_a_step_is_checked_again_and_holds_the_run(world: World) -> None:
    world.installed = False
    script = Script(world.answers(**{"Press Enter when done": ""}))
    tries = iter(["", "", "q"])
    _, out = world.run(lambda prompt: next(tries) if "Press Enter" in prompt else script(prompt))
    assert out.count("is not installed on acme/shop") == 3
    assert not (world.root / ".harness").exists()


@pytest.mark.spec077_AC5
def test_what_cannot_be_finished_yet_is_listed_and_does_not_hold_the_run(world: World) -> None:
    world.owner_adds_secrets()
    world.gh.default_files = []
    _, out = world.run(Script(world.answers(**{"Press Enter when done": "q"})))
    assert "Left to do:" in out and "required_checks" in out


@pytest.mark.spec077_AC5
def test_a_private_repository_on_a_free_plan_is_not_stuck(world: World) -> None:
    world.gh.private = True
    world.gh.refuse = {
        "GET repos/acme/shop/rulesets": "Upgrade to GitHub Pro or make this repository public"
    }
    world.gh.refuse["GET repos/acme/shop/rules/branches/main"] = "Upgrade to GitHub Pro"
    world.owner_adds_secrets()
    _, out = world.run()
    assert "branch rules" in out.lower() and "gh secret set" not in out
    assert not world.gh.rulesets


@pytest.mark.spec077_AC6
@pytest.mark.parametrize(
    ("system", "tool", "version", "command"),
    [
        ("Windows", "gh", None, "winget install --id GitHub.cli"),
        ("Darwin", "git", None, "brew install git"),
        ("Linux", "claude", "2.1.100", "claude.ai/install.sh"),
    ],
)
def test_a_missing_or_old_tool_is_named_with_how_to_install_it(
    world: World, system: str, tool: str, version: str | None, command: str
) -> None:
    world.computer.system = system
    world.computer.tools[tool] = version
    _, out = world.run()
    assert command in out


@pytest.mark.spec077_AC7
def test_a_missing_sign_in_is_started_in_the_terminal(world: World) -> None:
    world.computer.github_signed_in = False
    world.run(Script(world.answers(**{"Run `gh auth login`": "y"})))
    assert ("gh", "auth", "login") in world.computer.ran


@pytest.mark.spec077_AC7
def test_the_chat_shows_the_sign_in_command(world: World) -> None:
    world.computer.launcher = True
    world.claude_problem = "not signed in"
    step = world.chat()["step"]
    assert step["state"] == "owner" and "claude auth login" in step["text"]


@pytest.mark.spec077_AC8
def test_no_question_takes_a_secret_and_no_command_prints_one(world: World) -> None:
    script = Script(world.answers())
    _, out = world.run(script)
    assert not [p for p in script.prompts if "token" in p.lower() or "secret" in p.lower()]
    ran = [" ".join(command) for command in world.computer.ran]
    assert not [c for c in ran for bad in PRINTS_A_SECRET if bad in c]
    assert "subscription or api-key" in out.lower() or "Claude subscription" in out


@pytest.mark.spec077_AC8
def test_a_pasted_key_is_refused_and_never_shown(world: World) -> None:
    world.computer.launcher = True
    pasted = "-----BEGIN RSA PRIVATE KEY-----MIIEsecret"
    state = world.chat(f"--answer=key_file={pasted}", "--answer=app_id=1", "--answer=approvers=a")
    assert state["step"]["state"] == "ask"
    assert "MIIEsecret" not in json.dumps(state)


@pytest.mark.spec077_AC9
def test_the_first_step_sets_up_the_vidhi_command(world: World) -> None:
    assert world.chat()["step"]["id"] == "command"


@pytest.mark.spec077_AC10
@pytest.mark.parametrize(
    ("code", "next_step"), [(True, "describe what exists"), (False, "open an issue")]
)
def test_it_ends_by_saying_what_to_do_next(tmp_path: Path, code: bool, next_step: str) -> None:
    world = World(tmp_path, code=code)
    world.owner_adds_secrets()
    world.run()
    world.merge()
    status, out = world.run()
    assert status == 0, out
    assert "Next:" in out and next_step in out


@pytest.mark.spec077_AC12
def test_stopping_says_what_was_done_without_an_error(world: World) -> None:
    def ask(prompt: str) -> str:
        if "Do this?" in prompt:
            if world.computer.launcher:
                raise KeyboardInterrupt
            return "y"
        if "create/have" in prompt:
            return "have"
        return world.answers().get(prompt, str(world.key) if "key file" in prompt else "123456")

    code, out = world.run(ask)
    assert code == 0
    assert "Stopped. Done:" in out and "Traceback" not in out
    assert world.computer.launcher


@pytest.mark.spec077_AC3
def test_another_persons_pull_request_is_never_offered(world: World) -> None:
    world.owner_adds_secrets()
    world.run()
    world.gh.forks = {1}
    _, out = world.run()
    assert "/pull/1" not in out


@pytest.mark.spec077_AC3
def test_everything_written_to_the_settings_was_shown(tmp_path: Path) -> None:
    world = World(tmp_path, code=False)
    (world.root / "package.json").write_text("{}", "utf-8")
    world.owner_adds_secrets()
    _, out = world.run()
    for line in world.settings().splitlines():
        assert line in out


@pytest.mark.spec077_AC3
def test_a_yes_to_the_files_counts_only_for_the_answers_shown(world: World) -> None:
    world.computer.launcher = True
    known = [f"--answer=key_file={world.key}", "--answer=app_id=1", "--answer=approvers=ravi"]
    state = world.chat(*known)
    while state["step"]["id"] != "setup-pull-request":
        step = state["step"]
        state = world.chat(*known, "--apply", step["id"], "--code", step["code"], "--yes")
    first = [f"--answer={q['key']}={q['default']}" for q in state["step"]["questions"]]
    code = world.chat(*known, *first)["step"]["code"]
    other = [a.replace("checks=none", "checks=zzz") for a in first]
    world.chat(*known, *other, "--apply", "setup-pull-request", "--code", code, "--yes")
    assert world.gh.opened == {}


@pytest.mark.spec077_AC3
def test_step_names_have_no_spaces_so_they_can_be_passed_on(world: World) -> None:
    world.owner_adds_secrets()
    given = [f"--answer=key_file={world.key}", "--answer=app_id=1", "--answer=approvers=ravi"]
    state = world.chat(*given)
    for _ in range(40):
        step = state["step"]
        if not step or step["state"] not in ("can_do", "ask"):
            break
        assert " " not in step["id"]
        if step["state"] == "ask":
            given += [f"--answer={q['key']}={q['default']}" for q in step["questions"]]
            state = world.chat(*given)
        else:
            state = world.chat(*given, "--apply", step["id"], "--code", step["code"], "--yes")


@pytest.mark.spec077_AC4
def test_the_secret_command_works_in_windows_powershell(world: World) -> None:
    world.computer.system = "Windows"
    _, out = world.run()
    assert "Get-Content -Raw" in out and "VIDHI_AGENT_KEY <" not in out


@pytest.mark.spec077_AC4
def test_the_pull_request_holds_every_template_file(world: World) -> None:
    world.owner_adds_secrets()
    world.run()
    assert ".github/ISSUE_TEMPLATE/bug.yml" in world.gh.files(world.gh.opened[1])


@pytest.mark.spec077_AC2
def test_a_read_that_fails_is_not_taken_as_missing(world: World) -> None:
    world.gh.refuse = {"GET repos/acme/shop": "Bad Gateway (HTTP 502)"}
    world.gh.refuse_status = 502
    _, out = world.run()
    assert "gh repo create" not in out and "Bad Gateway" in out


@pytest.mark.spec077_AC5
def test_a_wrong_stack_is_asked_again(world: World) -> None:
    tries = iter(["pythn", "python"])
    base = Script(world.answers())
    _, out = world.run(lambda p: next(tries) if p.startswith("Stack") else base(p))
    assert "pythn" in out and world.gh.opened


@pytest.mark.spec077_AC2
def test_the_key_path_is_saved_in_full(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HOME", str(world.key.parent))
    world.run(Script(world.answers(**{"key file": '"~/team.pem"'})))
    assert world.computer.variables["VIDHI_AGENT_KEY_FILE"] == str(world.key.resolve())


@pytest.mark.spec077_AC5
def test_a_missing_secret_is_named_with_where_to_add_it(world: World) -> None:
    _, out = world.run()
    assert "Not found: secret `VIDHI_AGENT_KEY`" in out


@pytest.mark.spec077_AC6
def test_linux_gets_an_install_command_for_each_tool(world: World) -> None:
    world.computer.tools["gh"] = None
    _, out = world.run()
    assert "sudo apt install gh" in out
