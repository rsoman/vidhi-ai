"""Runs Claude Code for a team step. This is the only place the harness starts it."""

import json
import logging
import re
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from vidhi.adapters.processes import stop_group
from vidhi.core.base_list import team_settings
from vidhi.core.claude_sign_in import ON_SUBSCRIPTION, SIGN_IN_VARIABLES, SignIn
from vidhi.core.constants import AGENT_SLUG_VARIABLE, AGENT_TOKEN_VARIABLE
from vidhi.core.secret_scan import mask

Claude = Callable[[list[str], dict[str, str]], str]
# How often a running Claude that may have to be stopped is looked at.
LOOK_SECONDS = 0.1
# How long its last output is waited for once it has been ended.
LAST_SECONDS = 10


# Problems this adapter can only report, not fix, are logged as warnings. With no logging set
# up, Python shows warnings on stderr as plain text, so the person running the command sees them.
log = logging.getLogger(__name__)

# The only names a project's settings may pass into a team run through `keep`: a variable named as
# an owner login (HARNESS_OWNER by default). An allowlist, because a list of names that hold a
# sign-in (tokens, APPDATA, SSH_AUTH_SOCK...) can never be complete.
KEEPABLE = re.compile(r"[A-Z][A-Z0-9_]*OWNER")


# The only variables a team run inherits: what a program needs to start on Linux, macOS and Windows
# (path, home, temp, locale), nothing that holds a secret. APPDATA is left out on purpose: the
# GitHub CLI keeps the owner's sign-in there on Windows.
BASICS = (
    "PATH",
    "HOME",
    "USER",
    "SHELL",
    "TMP",
    "TEMP",
    "TMPDIR",
    "LANG",
    "LC_ALL",
    # Windows: the user's home, and what a program needs to find and start other programs.
    "USERPROFILE",
    "SYSTEMROOT",
    "WINDIR",
    "COMSPEC",
    "PATHEXT",
)


# The one git credential helper a team run has (with home set): a shell function that answers
# git's "get" with the agent App's token from $GH_TOKEN at the moment git asks, so the token is
# never written into any git setting. x-access-token is the user name GitHub expects with an App
# installation token.
# S105 (suppressed) takes "password=" for a hard-coded password; the helper holds no secret.
TOKEN_HELPER = (
    '!f() { test "$1" = get && echo username=x-access-token && echo "password=$GH_TOKEN"; }; f'  # noqa: S105
)


@dataclass(frozen=True)
class ClaudeOutput:
    """What one Claude Code process left behind: its output (the transcript, one JSON message per
    line), its error text, and whether it was stopped at its time limit."""

    stdout: str
    stderr: str = ""
    timed_out: bool = False


def claude_command(
    prompt: str, *, model: str, max_turns: int | None = None, plugin_dir: Path | None = None
) -> list[str]:
    """The command line for one team step: the step's skill as prompt, every message printed as
    one JSON line, and the base list as deny rules. plugin_dir loads the plugin from a folder."""
    command = ["claude", "-p", prompt, "--output-format", "stream-json", "--verbose"]
    # A tool server named by a file in the checkout would start with the run's secrets.
    command += ["--strict-mcp-config"]
    command += ["--model", model, "--settings", team_settings()]
    if max_turns is not None:
        command += ["--max-turns", str(max_turns)]
    if plugin_dir is not None:
        command += ["--plugin-dir", str(plugin_dir)]
    return command


# Claude Code's messages for a model it cannot use (unknown, not included, restricted), and the
# API's "not found" answer naming the model. Matched in the result text.
MODEL_REFUSED = re.compile(
    r"issue with the selected model|not a recognized model|model not found|isn't recognized"
    r"|restricted by your organization|not_found_error[^\n]*model",
    re.IGNORECASE,
)


def step_model_env(model: str) -> dict[str, str]:
    """Settings that put every helper a step starts on the step's model."""
    return {"CLAUDE_CODE_SUBAGENT_MODEL": model, "CLAUDE_CODE_SUBAGENT_MODEL_FORCE": "1"}


def model_refused(result: dict[str, Any]) -> bool:
    """Whether the run failed because Claude Code would not use the model. An ordinary error is not
    blamed on the model.
    """
    if not result.get("is_error") or result.get("modelUsage"):
        return False
    return bool(MODEL_REFUSED.search(str(result.get("result") or "")))


def result_message(stdout: str) -> dict[str, Any] | None:
    """Claude Code's final result from its output, or None. Turns are added up when a run has
    several parts.
    """
    found: dict[str, Any] | None = None
    turns = 0
    for line in stdout.splitlines():
        try:
            data: Any = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and cast(dict[str, Any], data).get("type") == "result":
            found = cast(dict[str, Any], data)
            turns += int(found.get("num_turns") or 0)
    if found is not None and "num_turns" in found:
        found = {**found, "num_turns": turns}
    return found


def minimal_env(  # noqa: PLR0913 (each is one choice about what a team run may see)
    source: dict[str, str],
    *,
    role: str,
    gh_config: Path,
    keep: tuple[str, ...] = (),
    home: Path | None = None,
    sign_in: SignIn = ON_SUBSCRIPTION,
) -> dict[str, str]:
    """The whole environment a team run gets, built from a short allowed list so the owner's tokens
    and sign-ins stay out. It is not a sandbox.
    """
    env = {name: source[name] for name in BASICS if name in source}
    if AGENT_TOKEN_VARIABLE in source:
        env["GH_TOKEN"] = source[AGENT_TOKEN_VARIABLE]
    # Claude gets only the sign-in in use; none at all when its kind is not known.
    env.update(sign_in.env_from(source))
    env["GH_CONFIG_DIR"] = str(gh_config)
    # An empty value switches off any saved git sign-in.
    env["GIT_CONFIG_COUNT"] = "1"
    env["GIT_CONFIG_KEY_0"] = "credential.helper"
    env["GIT_CONFIG_VALUE_0"] = ""
    for name in keep:
        if not KEEPABLE.fullmatch(name):
            raise ValueError(f"{name} may hold a sign-in; a team run only inherits *_OWNER names.")
    for name in (AGENT_SLUG_VARIABLE, *keep):
        if name in source:
            env[name] = source[name]
    env["HARNESS_ROLE"] = role
    if home is not None:
        _own_home(env, source, home)
    return env


def _own_home(env: dict[str, str], source: dict[str, str], home: Path) -> None:
    """Give the run an empty home folder, so it cannot use the owner's saved sign-ins."""
    owner_home = source.get("HOME") or source.get("USERPROFILE") or ""
    env["HOME"] = str(home)
    env["USERPROFILE"] = str(home)
    claude_dir = source.get("CLAUDE_CONFIG_DIR") or (
        str(Path(owner_home) / ".claude") if owner_home else ""
    )
    if claude_dir:
        env["CLAUDE_CONFIG_DIR"] = claude_dir
    slug = source.get(AGENT_SLUG_VARIABLE, "")
    if slug:
        name = f"{slug}[bot]"
        for role in ("AUTHOR", "COMMITTER"):
            env[f"GIT_{role}_NAME"] = name
            env[f"GIT_{role}_EMAIL"] = f"{name}@users.noreply.github.com"
    extra = [
        ("credential.helper", TOKEN_HELPER),
        ("url.https://github.com/.insteadOf", "git@github.com:"),
        ("url.https://github.com/.insteadOf", "ssh://git@github.com/"),
    ]
    first = int(env["GIT_CONFIG_COUNT"])
    for offset, (key, value) in enumerate(extra):
        env[f"GIT_CONFIG_KEY_{first + offset}"] = key
        env[f"GIT_CONFIG_VALUE_{first + offset}"] = value
    env["GIT_CONFIG_COUNT"] = str(first + len(extra))


def secret_values(env: dict[str, str]) -> tuple[str, ...]:
    """The run's own tokens and key, to be hidden wherever its words are shown or kept."""
    return tuple(env[name] for name in ("GH_TOKEN", *SIGN_IN_VARIABLES) if env.get(name))


def saved_sign_in(env: dict[str, str]) -> str:
    """How Claude Code says it is signed in with these settings, or "" when it cannot be read."""
    try:
        completed = subprocess.run(
            ["claude", "auth", "status"],  # noqa: S607 (fixed command, no shell)
            env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
            check=False, timeout=60,
        )  # fmt: skip
        # It ends with an error code when nobody is signed in, so only the text is read.
        said: Any = json.loads(completed.stdout)
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError):
        return ""
    return str(cast(dict[str, Any], said).get("authMethod") or "") if isinstance(said, dict) else ""


def run_claude_process(
    command: list[str],
    env: dict[str, str],
    *,
    timeout_s: float | None = None,
    cwd: Path | None = None,
    stop: threading.Event | None = None,
) -> ClaudeOutput:
    """Run Claude Code with exactly env and return what it printed. Secrets are masked in its error
    text, and a missing program gives a message. With stop, Claude is ended when it is set, and
    whatever Claude left running is ended with it.
    """
    timed_out = False
    try:
        if stop is None:
            completed = subprocess.run(  # noqa: S603 (fixed command, no shell)
                command, env=env, capture_output=True, text=True, encoding="utf-8",
                errors="replace", check=False, timeout=timeout_s, cwd=cwd,
            )  # fmt: skip
            stdout, stderr = completed.stdout, completed.stderr
        else:
            stdout, stderr, timed_out = _run_stoppable(command, env, cwd, timeout_s, stop)
    except FileNotFoundError:
        log.warning("Claude Code (`claude`) is not on PATH.")
        return ClaudeOutput(stdout="", stderr="")
    except subprocess.TimeoutExpired as stopped:
        timed_out = True
        stdout, stderr = _text(stopped.stdout), _text(stopped.stderr)
    if stderr:
        # The run's own tokens are masked by value too, whatever their shape.
        stderr = mask(stderr, known=secret_values(env))
        log.warning("%s", stderr)
    return ClaudeOutput(stdout=stdout, stderr=stderr, timed_out=timed_out)


def _run_stoppable(
    command: list[str],
    env: dict[str, str],
    cwd: Path | None,
    timeout_s: float | None,
    stop: threading.Event,
) -> tuple[str, str, bool]:
    """Run a command in a process group of its own. Give its output, its error text and whether
    it ran past its time. The whole group is ended at the end, however it ends."""
    deadline = None if timeout_s is None else time.monotonic() + timeout_s
    timed_out = False
    with subprocess.Popen(  # noqa: S603 (fixed command, no shell)
        command, env=env, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        encoding="utf-8", errors="replace", start_new_session=True,
    ) as process:  # fmt: skip
        try:
            while True:
                try:
                    return (*process.communicate(timeout=LOOK_SECONDS), timed_out)
                except subprocess.TimeoutExpired:
                    timed_out = deadline is not None and time.monotonic() >= deadline
                    # A program left behind holds the output open after Claude has ended.
                    if timed_out or stop.is_set() or process.poll() is not None:
                        stop_group(process)
                        # A program that left the group may still hold the output open.
                        return (*process.communicate(timeout=LAST_SECONDS), timed_out)
        finally:
            stop_group(process)


def _text(value: str | bytes | None) -> str:
    """Partial output from a stopped process as text: TimeoutExpired holds bytes, text or None."""
    if value is None:
        return ""
    return value.decode("utf-8", errors="replace") if isinstance(value, bytes) else value


def run_claude(command: list[str], env: dict[str, str]) -> str:
    """run_claude_process with no time limit, returning only the output; harness-step uses it."""
    return run_claude_process(command, env).stdout
