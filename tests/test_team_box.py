"""The container the team's commands run in: what is inside it, and what it can reach."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from collections.abc import Generator
from pathlib import Path

import pytest

from vidhi.adapters import docker
from vidhi.adapters.box_install import copy_plugin
from vidhi.core.box_commands import BoxAnswer, BoxCall, runs_outside
from vidhi.core.box_env import box_env
from vidhi.services.box_guard import load_box
from vidhi.services.team_box import BoxError, BoxSetup, TeamBox, open_box

IMAGE = "python:3.12"
ROOT = Path(__file__).parent.parent

needs_docker = pytest.mark.skipif(
    sys.platform == "win32" or (not os.environ.get("CI") and not docker.available()),
    reason="needs Docker",
)


def made_up() -> str:
    """A secret that is written in no file, so a search can only find the run's own."""
    return f"made-up-{uuid.uuid4().hex}"


# Every name under which a run may hold a key, token or sign-in.
SECRET_NAMES = (
    "CLAUDE_CODE_OAUTH_TOKEN",
    "ANTHROPIC_API_KEY",
    "GH_TOKEN",
    "GITHUB_TOKEN",
    "VIDHI_AGENT_TOKEN",
    "VIDHI_AGENT_KEY",
    "VIDHI_AGENT_KEY_FILE",
)


def test_no_key_or_sign_in_of_the_run_goes_into_the_container() -> None:
    """Only listed settings go in, with no sign-in, real or stand-in, and no model address."""
    secret = made_up()
    given = {"HARNESS_ROLE": "engineer", "GIT_AUTHOR_NAME": "bot", "HOME": "/root"}
    given |= dict.fromkeys(SECRET_NAMES, secret)
    given |= {"OWNERS_SECRET": secret, "PATH": "/host/bin"}
    inside = box_env(given, port=8765, socket="/x/door")
    assert secret not in inside.values()
    assert not set(SECRET_NAMES) & set(inside)
    assert "ANTHROPIC_BASE_URL" not in inside
    assert (inside["HARNESS_ROLE"], inside["GIT_AUTHOR_NAME"]) == ("engineer", "bot")
    assert inside["HTTPS_PROXY"] == "http://127.0.0.1:8765"
    assert inside["VIDHI_DOOR"] == "/x/door"
    assert "OWNERS_SECRET" not in inside and "PATH" not in inside


@pytest.mark.parametrize(
    ("program", "args", "outside"),
    [
        ("harness-ledger", ("show", "7"), True),
        ("harness-github", ("push",), True),
        ("harness-rules", ("show", "qa"), False),
        ("harness-architecture-review", ("files",), False),
        ("harness-architecture-review", ("draft", "7"), True),
        ("harness-hook", (), False),
    ],
)
def test_only_commands_that_need_github_leave_the_container(
    program: str, args: tuple[str, ...], outside: bool
) -> None:
    """The rest read the team's files, so they run where those are."""
    assert runs_outside(program, args) == outside


# Run by the team's commands: it looks around from inside and says what it found.
PROBE = """
import json, os, shutil, socket, subprocess, sys

secret = sys.argv[1][::-1].encode()
hidden = sys.argv[2:]

def said(*command):
    done = subprocess.run(command, capture_output=True, text=True)
    return [done.returncode, done.stdout + done.stderr]

def writes(path):
    try:
        open(path, "w").close()
        return True
    except OSError:
        return False

def moves(path):
    try:
        os.rename(path, path + ".away")
        return True
    except OSError:
        return False

def reaches():
    try:
        socket.create_connection(("1.1.1.1", 443), timeout=3)
        return True
    except OSError:
        return False

def holds(path):
    try:
        if not os.path.isfile(path) or os.path.getsize(path) > 2_000_000:
            return False
        with open(path, "rb") as file:
            return secret in file.read()
    except OSError:
        return False

def mounted():
    for line in open("/proc/self/mountinfo"):
        point = line.split()[4]
        if point != "/" and not point.startswith(("/proc", "/sys", "/dev")):
            yield point

found = [name for name in mounted() if holds(name)]
for point in [*mounted(), "/root", "/home", "/tmp", "/etc"]:
    for root, _, names in os.walk(point):
        found += [os.path.join(root, n) for n in names if holds(os.path.join(root, n))]
found += [p for p in os.listdir("/proc") if p.isdigit() and holds(f"/proc/{p}/environ")]
plugin = os.environ["CLAUDE_PLUGIN_ROOT"]
harness = os.path.dirname(plugin)
defaults = os.environ["VIDHI_SETTINGS_ROOT"]
print(json.dumps({
    "secret_found": found,
    "env": dict(os.environ),
    "claude": shutil.which("claude"),
    "managed": os.path.exists("/etc/claude-code"),
    "seen": [path for path in hidden if os.path.exists(path)],
    "read_only": [writes(os.path.join(folder, "x")) for folder in (plugin, defaults + "/.harness")],
    "tools": [writes(os.path.join(harness, name, "x")) for name in ("bin", "harness", "python")],
    "moved": [moves(path) for path in (plugin, defaults, os.path.join(harness, "bin"))],
    "defaults": open(defaults + "/.harness/project.toml").read(),
    "network": reaches(),
    "outside": said("uvx", "--from", plugin, "harness-ledger", "show", "7"),
    "inside": said("uvx", "--from", plugin, "harness-rules", "--help"),
    "writes": [writes(plugin + "/x"), writes("made-inside")],
    "temp": writes(os.environ["TMPDIR"] + "/made-in-temp"),
}))
"""


@pytest.fixture
def work() -> Generator[Path]:
    """A clone for the team to work in."""
    made = Path(tempfile.mkdtemp(prefix="work"))
    subprocess.run(["git", "init", "-q", str(made)], check=True)
    yield made
    shutil.rmtree(made, ignore_errors=True)


@pytest.fixture
def default(tmp_path: Path) -> Path:
    """The default branch's settings, as the harness sets them aside."""
    made = tmp_path / "default"
    (made / ".harness").mkdir(parents=True)
    (made / ".harness" / "project.toml").write_text("of main", encoding="utf-8")
    return made


def setup_of(tmp_path: Path, work: Path, image: str = IMAGE, **more: object) -> BoxSetup:
    """What a container is made from, with the team's folder and Claude Code's own beside it."""
    for name in ("team", "claude-temp"):
        (tmp_path / name).mkdir(exist_ok=True)
    values: dict[str, object] = {
        "image": image,
        "work": work,
        "temp": tmp_path / "team",
        "claude_temp": tmp_path / "claude-temp",
        "plugin": ROOT,
        "sites": (),
        "env": {"HARNESS_ROLE": "engineer"},
    }
    return BoxSetup(**(values | more))  # type: ignore[arg-type]


def through(team: TeamBox, line: str, work: Path) -> subprocess.CompletedProcess[str]:
    """Run one line the way Claude Code does: through the wrapper, outside, in the clone."""
    words = [str(team.wrapper), line]
    return subprocess.run(words, cwd=work, capture_output=True, text=True, check=False)


@needs_docker
def test_the_container_has_the_tools_no_secret_and_only_one_way_out(  # noqa: PLR0915
    work: Path, default: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The team's commands look around from inside a real container."""
    # A machine set up to reach the internet through a proxy with a password.
    proxy = {"httpProxy": "http://me:password-of-the-proxy@proxy.invalid:1"}
    config = tmp_path / "docker"
    config.mkdir()
    (config / "config.json").write_text(json.dumps({"proxies": {"default": proxy}}))
    monkeypatch.setenv("DOCKER_CONFIG", str(config))
    secret = made_up()
    for name in SECRET_NAMES:
        monkeypatch.setenv(name, secret)
    ran: list[BoxCall] = []

    def run(asked: BoxCall) -> BoxAnswer:
        """Note the command the harness was asked to run."""
        ran.append(asked)
        return BoxAnswer(0, "from outside", "")

    assert docker.fetch(IMAGE)
    env = {"HARNESS_ROLE": "engineer"} | dict.fromkeys(SECRET_NAMES, secret)
    setup = setup_of(tmp_path, work, env=env, commands=run, settings=default)
    (setup.temp / "probe.py").write_text(PROBE, encoding="utf-8")
    with open_box(setup) as team:
        hidden = [str(team.box), str(setup.claude_temp), str(team.box / "box.json")]
        line = f"python {setup.temp}/probe.py {secret[::-1]} {' '.join(hidden)}"
        done = through(team, line, work)
        box = load_box(team.box)
        wrapper, folder, name = team.wrapper, team.box, team.name
        assert wrapper.is_file() and os.access(wrapper, os.X_OK)
        assert (box.name, box.clone, box.temp) == (name, work, setup.temp)
        assert box.claude_temp == setup.claude_temp
    assert done.returncode == 0, done.stderr
    found = json.loads(done.stdout.splitlines()[-1])
    # The description is kept where the container cannot see or change it.
    assert not folder.is_relative_to(work) and not folder.is_relative_to(setup.temp)
    assert found["seen"] == []
    assert secret not in done.stdout + done.stderr
    assert secret not in dict(box.env).values()
    assert found["secret_found"] == []
    assert not set(SECRET_NAMES) & set(found["env"])
    assert "ANTHROPIC_BASE_URL" not in found["env"]
    assert (found["claude"], found["managed"]) == (None, False)
    assert found["env"]["TMPDIR"] == str(setup.temp)
    assert found["temp"] and (setup.temp / "made-in-temp").is_file()
    # What the guard lets the file tools read is where the container sees it.
    assert Path(found["env"]["CLAUDE_PLUGIN_ROOT"]) in box.read_only
    assert Path(found["env"]["VIDHI_SETTINGS_ROOT"]) in box.read_only
    assert found["network"] is False
    assert found["outside"] == [0, "from outside"]
    assert "usage: harness-rules" in found["inside"][1]
    assert (ran[0].args, len(ran)) == (("show", "7"), 1)
    assert found["writes"] == [False, True]
    assert (work / "made-inside").is_file()
    assert "password-of-the-proxy" not in done.stdout
    assert (found["read_only"], found["tools"]) == ([False, False], [False, False, False])
    assert found["moved"] == [False, False, False]
    assert found["defaults"] == "of main"
    assert not wrapper.exists() and not folder.exists()
    assert not docker.state(name).running


def test_the_containers_copy_of_the_plugin_holds_no_private_files(tmp_path: Path) -> None:
    """Only the plugin's own files go in, not what lies beside them in a checkout."""
    source, copy = tmp_path / "source", tmp_path / "copy"
    for name in ("src/a.py", "skills/s.md", ".claude-plugin/plugin.json"):
        (source / name).parent.mkdir(parents=True, exist_ok=True)
        (source / name).write_text("x", encoding="utf-8")
    for name in (".env", "node_modules/m.js"):
        (source / name).parent.mkdir(parents=True, exist_ok=True)
        (source / name).write_text("private", encoding="utf-8")
    copy_plugin(source, copy)
    found = sorted(p.relative_to(copy).as_posix() for p in copy.rglob("*") if p.is_file())
    assert found == [".claude-plugin/plugin.json", "skills/s.md", "src/a.py"]


def test_an_untracked_file_of_a_checkout_stays_outside(tmp_path: Path) -> None:
    """In a git checkout, only the files git keeps are copied."""
    source = tmp_path / "source"
    source.mkdir()
    subprocess.run(["git", "init", "-q", str(source)], check=True)
    (source / "kept.py").write_text("x", encoding="utf-8")
    subprocess.run(["git", "-C", str(source), "add", "kept.py"], check=True)
    (source / "key.pem").write_text("private", encoding="utf-8")
    copy_plugin(source, tmp_path / "copy")
    assert [path.name for path in (tmp_path / "copy").iterdir()] == ["kept.py"]


@needs_docker
def test_a_command_of_the_harness_gets_the_projects_values_and_says_how_it_ended(
    work: Path, tmp_path: Path
) -> None:
    """The install command runs this way, before Claude starts."""
    setup = setup_of(tmp_path, work, values=(("DB_NAME", "one"),))
    with open_box(setup) as team:
        assert team.run(["sh", "-c", 'test "$DB_NAME" = one'], seconds=60)
        assert not team.run(["sh", "-c", "exit 3"], seconds=60)


@needs_docker
def test_nothing_is_left_behind_when_the_team_breaks_its_folders(
    work: Path, tmp_path: Path
) -> None:
    """The team removing the socket or making a folder unreadable does not stop the clearing up."""
    setup = setup_of(tmp_path, work)
    with open_box(setup) as team:
        line = 'rm "$VIDHI_DOOR"; mkdir "$VIDHI_DOOR"; mkdir -p "$HOME/x/y"; chmod 000 "$HOME/x"'
        assert through(team, line, work).returncode == 0
        name, folder = team.name, team.folder
    assert not folder.exists()
    assert not docker.state(name).running


@needs_docker
def test_a_container_that_cannot_start_stops_the_step(work: Path, tmp_path: Path) -> None:
    """Nothing runs outside a container instead."""
    setup = setup_of(tmp_path, work, "vidhi-no-such-image:0")
    with pytest.raises(BoxError), open_box(setup):
        pytest.fail("the container must not start")
