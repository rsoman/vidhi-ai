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
from vidhi.adapters.door import Reach
from vidhi.core.box_commands import BoxAnswer, BoxCall, runs_outside
from vidhi.core.box_env import box_env
from vidhi.core.claude_sign_in import API_KEY, SUBSCRIPTION, Kind
from vidhi.services.team_box import BoxSetup, open_box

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
    given |= {name: MADE_UP, "SECRET_OF_THE_OWNER": MADE_UP, "PATH": "/host/bin"}
    inside = box_env(given, kind=kind, port=8765, socket="/x/door")
    assert MADE_UP not in inside.values()
    assert inside[name] != MADE_UP
    assert (inside["HARNESS_ROLE"], inside["GIT_AUTHOR_NAME"]) == ("engineer", "bot")
    assert inside["ANTHROPIC_BASE_URL"] == inside["HTTPS_PROXY"] == "http://127.0.0.1:8765"
    assert "SECRET_OF_THE_OWNER" not in inside and "PATH" not in inside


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
exec python - <<'END'
import json, os, socket, subprocess, urllib.request

def said(*command):
    done = subprocess.run(command, capture_output=True, text=True)
    return [done.returncode, done.stdout + done.stderr]

def writes(path):
    try:
        open(path, "w").close()
        return True
    except OSError:
        return False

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
print(json.dumps({
    "env": dict(os.environ),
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


@pytest.mark.skipif(
    sys.platform == "win32" or (not os.environ.get("CI") and not docker.available()),
    reason="needs Docker",
)
def test_the_container_has_the_tools_and_only_one_way_out(work: Path, tmp_path: Path) -> None:
    """A stand-in for Claude looks around from inside a real container."""
    probe = tmp_path / "claude" / "claude"
    probe.parent.mkdir()
    probe.write_text(PROBE, encoding="utf-8")
    probe.chmod(0o755)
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
        )
        with open_box(setup, Reach(claude.address)) as team:
            env = {"HARNESS_ROLE": "engineer", "GH_TOKEN": MADE_UP}
            said = team(["claude", "-p", "x"], env)
            folder = team.folder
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
