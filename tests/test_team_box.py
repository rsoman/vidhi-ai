"""The container the team runs in: what is inside it, and what it can reach."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Generator
from pathlib import Path

import pytest

from vidhi.adapters import docker
from vidhi.adapters.box_install import copy_plugin
from vidhi.adapters.door import Reach
from vidhi.core.base_list import team_settings
from vidhi.core.box_commands import BoxAnswer, BoxCall, runs_outside
from vidhi.core.box_env import box_env
from vidhi.core.claude_sign_in import API_KEY, SUBSCRIPTION, Kind
from vidhi.services.team_box import BoxError, BoxSetup, open_box

from .test_door import MADE_UP, service

IMAGE = "python:3.12"
ROOT = Path(__file__).parent.parent


@pytest.mark.parametrize(
    ("kind", "name"), [(SUBSCRIPTION, "CLAUDE_CODE_OAUTH_TOKEN"), (API_KEY, "ANTHROPIC_API_KEY")]
)
def test_no_key_of_the_run_goes_into_the_container(kind: Kind, name: str) -> None:
    """Only listed settings go in, with a stand-in where Claude Code wants a sign-in."""
    given = {"HARNESS_ROLE": "engineer", "GIT_AUTHOR_NAME": "bot", "HOME": "/root"}
    given |= {"GH_TOKEN": MADE_UP, "GITHUB_TOKEN": MADE_UP, "VIDHI_AGENT_TOKEN": MADE_UP}
    given |= {name: MADE_UP, "OWNERS_SECRET": MADE_UP, "PATH": "/host/bin"}
    inside = box_env(given, kind=kind, port=8765, socket="/x/door")
    assert MADE_UP not in inside.values()
    assert inside[name] != MADE_UP
    assert (inside["HARNESS_ROLE"], inside["GIT_AUTHOR_NAME"]) == ("engineer", "bot")
    assert inside["ANTHROPIC_BASE_URL"] == inside["HTTPS_PROXY"] == "http://127.0.0.1:8765"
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


# Stands in for Claude Code: it looks around from inside and says what it found.
PROBE = """#!/bin/sh
PROBE_SELF="$0" exec python - "$@" <<'END'
import json, os, socket, subprocess, sys, urllib.request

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

TOOLS = ("bin", "harness", "python")

def above(path):
    for _ in range(3):
        path = os.path.dirname(path)
        yield path

def reaches():
    try:
        socket.create_connection(("1.1.1.1", 443), timeout=3)
        return True
    except OSError:
        return False

data = os.path.join(os.environ["HOME"], ".claude/plugins/data/vidhi-inline")
version = [name for name in os.listdir(data) if name.startswith("venv-")][0][5:]
plugin = os.environ["CLAUDE_PLUGIN_ROOT"]
call = json.dumps({"model": "m", "messages": [{"role": "user", "content": "hi"}]}).encode()
direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
asked = urllib.request.Request(os.environ["ANTHROPIC_BASE_URL"] + "/v1/messages", call)
asked.add_header("content-type", "application/json")
settings = sys.argv[sys.argv.index("--settings") + 1]
open(os.environ["VIDHI_GUARD_SIGN"], "w").close()
claude = os.path.dirname(os.environ["PROBE_SELF"])
home = os.environ["HOME"]
print(json.dumps({
    "args": sys.argv[1:],
    "settings": os.path.isfile(settings),
    "beside": sorted(os.listdir(claude)),
    "started": open("/proc/1/environ", "rb").read().decode(),
    "read_only": [writes(os.path.join(folder, "x")) for folder in (claude, data)],
    "managed": writes("/etc/claude-code/managed-settings.json"),
    "moved": [moves(path) for path in (data, *above(data))],
    "tools": [writes(os.path.join(os.path.dirname(plugin), name, "x")) for name in TOOLS],
    "env": dict(os.environ),
    "defaults": open(os.environ["VIDHI_SETTINGS_ROOT"] + "/.harness/project.toml").read(),
    "defaults_writable": writes(os.environ["VIDHI_SETTINGS_ROOT"] + "/.harness/x"),
    "network": reaches(),
    "outside": said("uvx", "--from", plugin, "harness-ledger", "show", "7"),
    "inside": said("uvx", "--from", plugin, "harness-rules", "--help"),
    "guard": os.path.exists(data) and [
        name for name in os.listdir(data) if name.startswith("venv-")
    ],
    "hook": said(os.path.join(data, "venv-" + version, "Scripts", "harness-hook.exe")),
    "writes": [writes(plugin + "/x"), writes(data + "/x"), writes("made-inside")],
    "model": direct.open(asked, timeout=30).read().decode(),
}))
END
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


@pytest.mark.skipif(
    sys.platform == "win32" or (not os.environ.get("CI") and not docker.available()),
    reason="needs Docker",
)
def test_the_container_has_the_tools_and_only_one_way_out(
    work: Path, default: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A stand-in for Claude looks around from inside a real container."""
    probe = tmp_path / "claude" / "claude"
    probe.parent.mkdir()
    probe.write_text(PROBE, encoding="utf-8")
    probe.chmod(0o755)
    (probe.parent / "neighbour").write_text("private", encoding="utf-8")
    # A machine set up to reach the internet through a proxy with a password.
    proxy = {"httpProxy": "http://me:password-of-the-proxy@proxy.invalid:1"}
    config = tmp_path / "docker"
    config.mkdir()
    (config / "config.json").write_text(json.dumps({"proxies": {"default": proxy}}))
    monkeypatch.setenv("DOCKER_CONFIG", str(config))
    ran: list[BoxCall] = []

    def run(asked: BoxCall) -> BoxAnswer:
        """Note the command the harness was asked to run."""
        ran.append(asked)
        return BoxAnswer(0, "from outside", "")

    assert docker.fetch(IMAGE)
    with service() as claude:
        claude.hold.set()
        setup = BoxSetup(
            image=IMAGE,
            work=work,
            plugin=ROOT,
            claude=probe,
            sites=(),
            kind=SUBSCRIPTION,
            secret=MADE_UP,
            commands=run,
            instructions="Rules of the project.",
            settings=default,
        )
        with open_box(setup, Reach(claude.address)) as team:
            sign = tmp_path / "guard-was-called"
            env = {"HARNESS_ROLE": "engineer", "GH_TOKEN": MADE_UP, "VIDHI_GUARD_SIGN": str(sign)}
            command = ["claude", "-p", "x", "--settings", team_settings()]
            said = team([*command, "--plugin-dir", str(ROOT)], env)
            folder = team.folder
        assert claude.got, (said.stdout, said.stderr)
        sent = claude.got[0][1]
    found = json.loads(said.stdout.splitlines()[-1])
    assert MADE_UP not in said.stdout
    assert sent["authorization"] == f"Bearer {MADE_UP}"
    assert found["network"] is False
    assert found["outside"] == [0, "from outside"]
    assert "usage: harness-rules" in found["inside"][1]
    assert (ran[0].args, len(ran)) == (("show", "7"), 1)
    assert found["guard"]
    # The guard's program starts, and with no settings it blocks.
    assert found["hook"][0] == 2, found["hook"]
    assert found["writes"] == [False, False, True]
    assert "data: one" in found["model"]
    assert (work / "made-inside").is_file()
    assert not folder.exists()
    assert found["settings"] and sign.is_file()
    assert found["beside"] == ["claude"]
    assert found["args"][found["args"].index("--setting-sources") + 1] == ""
    assert str(ROOT) not in found["args"]
    assert "password-of-the-proxy" not in said.stdout
    assert (found["read_only"], found["tools"]) == ([False, False], [False, False, False])
    assert found["moved"] == [False, False, False, False]
    assert found["managed"] is False
    assert (found["defaults"], found["defaults_writable"]) == ("of main", False)
    assert found["args"][found["args"].index("--append-system-prompt") + 1].startswith(
        setup.instructions
    )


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


@pytest.mark.skipif(
    sys.platform == "win32" or (not os.environ.get("CI") and not docker.available()),
    reason="needs Docker",
)
@pytest.mark.parametrize("image", [IMAGE, "vidhi-no-such-image:0"])
def test_nothing_is_left_behind_when_a_step_goes_wrong(
    work: Path, tmp_path: Path, image: str
) -> None:
    """A run past its time is ended with its container; a container that cannot start stops the
    step. The team breaking the socket file does not stop the clearing up."""
    claude = tmp_path / "claude"
    claude.write_text(
        '#!/bin/sh\nrm "$VIDHI_DOOR"; mkdir "$VIDHI_DOOR"; mkdir -p "$HOME/x/y"\n'
        'chmod 000 "$HOME/x"; sleep 300\n',
        encoding="utf-8",
    )
    claude.chmod(0o755)
    setup = BoxSetup(image, work, ROOT, claude, (), SUBSCRIPTION, MADE_UP)
    if image != IMAGE:
        with pytest.raises(BoxError), open_box(setup):
            pytest.fail("the container must not start")
        return
    with open_box(setup) as team:
        said = team(["claude"], {}, timeout_s=8)
        name, folder = team.name, team.folder
        assert said.timed_out
        assert not docker.state(name).running
    assert not folder.exists()


@pytest.mark.skipif(
    sys.platform == "win32" or (not os.environ.get("CI") and not docker.available()),
    reason="needs Docker",
)
def test_one_runs_guard_sign_does_not_count_for_the_next(work: Path, tmp_path: Path) -> None:
    """Each run has to show for itself that the guard ran."""
    claude = tmp_path / "claude"
    claude.write_text(
        '#!/bin/sh\n[ "$1" = first ] && touch "$VIDHI_GUARD_SIGN"\nexit 0\n', encoding="utf-8"
    )
    claude.chmod(0o755)
    setup = BoxSetup(IMAGE, work, ROOT, claude, (), SUBSCRIPTION, MADE_UP)
    signs = [tmp_path / "one", tmp_path / "two"]
    with open_box(setup) as team:
        for word, sign in zip(("first", "second"), signs, strict=True):
            team(["claude", word], {"VIDHI_GUARD_SIGN": str(sign)})
    assert [sign.is_file() for sign in signs] == [True, False]
