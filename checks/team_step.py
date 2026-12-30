"""Runs one team step the way the harness does on GitHub, with planned tool calls."""

import json
import os
import re
import socket
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import pytest

from checks.stand_in_model import Call, Model, call_id
from checks.team_project import AGENT_KEY, IMAGE, MODEL_KEY, make_project
from vidhi.adapters.claude_cli import claude_command
from vidhi.adapters.door import Reach
from vidhi.cli.claude_run import claude_run_from_environment
from vidhi.core.constants import GUARD_SIGN_VARIABLE
from vidhi.core.project import load_project
from vidhi.services import plugin_check
from vidhi.services.box_step import BoxedStep
from vidhi.services.sign_in import run_sign_in
from vidhi.services.team_env import team_env

SOURCE = Path(__file__).resolve().parents[1]
MODEL_NAME = "claude-haiku-5-5"
TOOLS = "Bash,Read,Write,Edit,Glob,Grep,WebFetch,WebSearch"
# Passed on to Claude only so that the hooks can fetch packages where a proxy is in the way.
NETWORK = re.compile(
    r"(?i)^(https?_proxy|ssl_cert_(file|dir)|uv_native_tls|uv_index_url|node_extra_ca_certs"
    r"|requests_ca_bundle)$"
)
NOT_FOR_THE_CHECK = (
    "GH_TOKEN",
    "GITHUB_TOKEN",
    "CLAUDE_CODE_OAUTH_TOKEN",
    "VIDHI_RULES_DIR",
    "CLAUDE_PLUGIN_ROOT",
    "VIDHI_BOX",
)


@dataclass(frozen=True)
class Step:
    """What one step showed: each tool's result, the refusals, and everything the model saw."""

    results: list[tuple[bool, str]]
    refused: tuple[str, ...]
    seen: str
    plugin_problem: str | None
    guard_loaded: bool
    # How often the step's container was frozen and let go.
    pauses: int
    unpauses: int


def _listed_site(name: str, port: int) -> socket.socket:
    """Stands in for a listed website: it answers one greeting."""
    near, far = socket.socketpair()

    def answer() -> None:
        """Answer the greeting and hang up."""
        with far:
            if far.recv(100):
                far.sendall(b"pong")

    threading.Thread(target=answer, daemon=True).start()
    return near


def _container_events(since: int, event: str) -> int:
    """How often Docker saw this happen to a container of the step's image."""
    words = ["docker", "events", "--since", str(since), "--until", str(int(time.time()) + 1)]
    words += [
        "--filter",
        f"event={event}",
        "--filter",
        f"image={IMAGE}",
        "--format",
        "{{.Actor.ID}}",
    ]
    done = subprocess.run(words, capture_output=True, text=True, check=True)
    return len(done.stdout.split())


def run_step(folder: Path, model: Model, plan: list[Call], returned: Path) -> Step:
    """Make the project, run the planned calls as one step and give what came of them."""
    with pytest.MonkeyPatch.context() as patch:
        for name in NOT_FOR_THE_CHECK:
            patch.delenv(name, raising=False)
        for name, text in (
            ("GITHUB_ACTIONS", "true"),
            ("VIDHI_DEFAULT_BRANCH", "main"),
            ("VIDHI_PLUGIN_DIR", str(SOURCE)),
            ("ANTHROPIC_API_KEY", MODEL_KEY),
            ("VIDHI_AGENT_TOKEN", AGENT_KEY),
            ("VIDHI_STEP_TIMEOUT_MIN", "10"),
            ("HARNESS_OWNER", "check-owner"),
            ("GITHUB_REPOSITORY", "o/check"),
        ):
            patch.setenv(name, text)
        return _run(make_project(folder), model, plan, returned)


def _run(checkout: Path, model: Model, plan: list[Call], returned: Path) -> Step:
    """Start Claude for the engineer in the checkout."""
    model.plan = plan
    run = claude_run_from_environment(checkout)
    assert isinstance(run.box, BoxedStep), "the step has no container"
    run.box.reach = Reach(connect=_listed_site)
    since = int(time.time())
    project = load_project(checkout)
    source = dict(os.environ)
    with team_env(
        source, project, role="engineer", model=MODEL_NAME, sign_in=run_sign_in(source)
    ) as env:
        env["ANTHROPIC_BASE_URL"] = model.url
        env["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"] = "1"
        env.update({name: text for name, text in source.items() if NETWORK.match(name)})
        env["NO_PROXY"] = env["no_proxy"] = "127.0.0.1,localhost"
        problem = plugin_check.plugin_problem(
            "implement", model=MODEL_NAME, plugin_dir=run.plugin_dir, env=env, start=run.box.check
        )
        command = claude_command(
            "go", model=MODEL_NAME, plugin_dir=run.plugin_dir, max_turns=len(plan) + 5
        )
        command += ["--allowedTools", TOOLS]
        run.box.returns(returned)
        output = run.claude(command, env)
        guard = Path(env[GUARD_SIGN_VARIABLE]).exists()
    results = _results(output)
    missing = (True, "<the call was not made>")
    return Step(
        [results.get(call_id(turn), missing) for turn in range(len(plan))],
        run.box.refused,
        "\n".join(model.requests) + output,
        problem,
        guard,
        _container_events(since, "pause"),
        _container_events(since, "unpause"),
    )


def _results(output: str) -> dict[str, tuple[bool, str]]:
    """Each tool call's result by its name: whether it failed, and what it said."""
    found: dict[str, tuple[bool, str]] = {}
    for line in output.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("type") != "user":
            continue
        for block in event["message"]["content"]:
            if isinstance(block, dict) and block.get("type") == "tool_result":
                content = block.get("content")
                if isinstance(content, list):
                    content = " ".join(str(part.get("text", "")) for part in content)
                found[block["tool_use_id"]] = (bool(block.get("is_error")), str(content))
    return found
