"""Running Claude Code (`claude -p`) for a team step: its command line, its environment, its output.

Why one module: this is the only place the harness starts Claude Code. The step runner and the
review on GitHub both call it, and the red check reuses its locked-down environment so code an
agent wrote never sees the owner's tokens.
"""

import json
import logging
import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from vidhi.core.constants import AGENT_SLUG_VARIABLE, AGENT_TOKEN_VARIABLE
from vidhi.core.secret_scan import mask

Claude = Callable[[list[str], dict[str, str]], str]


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
    """The command line that runs one team step in Claude Code, without a shell.

    Why: the prompt is the plugin's skill for the step (skills are named after the plugin, so
    "/vidhi:<step> <pr>"). stream-json with --verbose prints every message of the run, one JSON
    object per line, which is both the transcript and where the result message is found.
    max_turns caps the run when the project sets a cap for the step; plugin_dir points Claude
    Code at a plugin checkout instead of the installed plugin.
    """
    command = [
        "claude",
        "-p",
        prompt,
        "--output-format",
        "stream-json",
        "--verbose",
        "--model",
        model,
    ]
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
    """The environment variables that put every subagent of a step on the step's model.

    Why: a step can start subagents, and Claude Code would otherwise let a subagent's definition,
    or Claude itself, pick another model for them. With CLAUDE_CODE_SUBAGENT_MODEL_FORCE on,
    Claude Code ignores both and uses CLAUDE_CODE_SUBAGENT_MODEL for every subagent (Claude Code
    2.1.257 or later).
    """
    return {"CLAUDE_CODE_SUBAGENT_MODEL": model, "CLAUDE_CODE_SUBAGENT_MODEL_FORCE": "1"}


def model_refused(result: dict[str, Any]) -> bool:
    """Whether the run ended because Claude Code refused the model it was given.

    Why it can only be read afterwards: Claude Code does not check --model at start; the run
    starts and its first request fails, so the run ends with an error result.

    How: the result must be an error, no model may have done any work (modelUsage empty), and its
    text must match one of the refusal messages (MODEL_REFUSED). All three, so an ordinary error,
    such as a missing sign-in, is never blamed on the model.
    """
    if not result.get("is_error") or result.get("modelUsage"):
        return False
    return bool(MODEL_REFUSED.search(str(result.get("result") or "")))


def result_message(stdout: str) -> dict[str, Any] | None:
    """Claude Code's result message from its output, or None if there is none.

    How: the output is one JSON message per line (stream-json). Lines that are not JSON objects
    are skipped; the last message whose type is "result" wins, because a later turn (for example
    after a background task) can follow an earlier result. A single JSON document, as the json
    output format prints, is one line and reads the same way.
    """
    found: dict[str, Any] | None = None
    for line in stdout.splitlines():
        try:
            data: Any = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and cast(dict[str, Any], data).get("type") == "result":
            found = cast(dict[str, Any], data)
    return found


def minimal_env(
    source: dict[str, str],
    *,
    role: str,
    gh_config: Path,
    keep: tuple[str, ...] = (),
    home: Path | None = None,
) -> dict[str, str]:
    """The whole environment a team run gets, built from source (normally os.environ).

    Why: an agent can print its environment, so anything in it could leak, and a stored sign-in on
    the machine would let it act as the owner. The run gets the basics, the agent App's short-lived
    token as GH_TOKEN, the Claude token, its role, and the two names that say whom to trust (the
    agent App's slug and the owner's login). Never the owner's GITHUB_TOKEN, the agent App's key
    (VIDHI_AGENT_KEY, VIDHI_AGENT_KEY_FILE) or any other variable of the owner's. Commands inside
    the run that try to undo this are blocked best effort by vidhi.core.guard (SIGN_IN_CHANGE); this
    is a strong default on a person's machine, not a sandbox.

    How:
    1. copy only the BASICS that exist;
    2. pass VIDHI_AGENT_TOKEN on as GH_TOKEN (the name the gh CLI reads), and nothing else as it;
    3. copy CLAUDE_CODE_OAUTH_TOKEN if present;
    4. point the GitHub CLI at gh_config, an empty folder, and switch off git's credential helpers
       through GIT_CONFIG_COUNT (an empty credential.helper resets the list), so neither gh's stored
       sign-in nor a credential helper is used;
    5. copy the agent App's slug and the names in keep (the variable that holds the owner's login),
       so harness-ledger inside the run knows whose comments to trust; a keep name that is not an
       owner name (KEEPABLE) raises ValueError instead of being copied;
    6. set HARNESS_ROLE from the step, overwriting any value left in the person's environment;
    7. with home (harness-step always gives one, port 6), the run gets that empty folder as HOME and
       USERPROFILE, so git cannot use the owner's SSH keys or .netrc (_own_home).
    """
    env = {name: source[name] for name in BASICS if name in source}
    if AGENT_TOKEN_VARIABLE in source:
        env["GH_TOKEN"] = source[AGENT_TOKEN_VARIABLE]
    if "CLAUDE_CODE_OAUTH_TOKEN" in source:
        env["CLAUDE_CODE_OAUTH_TOKEN"] = source["CLAUDE_CODE_OAUTH_TOKEN"]
    env["GH_CONFIG_DIR"] = str(gh_config)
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
    """Give the run its own empty home folder, and name what it still needs from the owner's.

    Why: the owner's home holds SSH keys, .netrc and other sign-ins that git and other tools would
    use silently (the known limit carried from port 4).

    How, changing env in place:
    1. HOME and USERPROFILE (Windows) become home;
    2. CLAUDE_CONFIG_DIR stays the owner's Claude Code folder (as set, else ~/.claude under the
       owner's HOME, or USERPROFILE on Windows), where the vidhi plugin and its settings are; the
       Claude token is passed anyway, so this opens nothing new;
    3. git's identity comes from the agent App's slug (<slug>[bot]), since there is no global
       git config any more; without a slug git asks the repository's own config;
    4. git settings through GIT_CONFIG_COUNT, after the reset of stored helpers (index 0): one
       credential helper that reads $GH_TOKEN when asked (TOKEN_HELPER), and SSH addresses of
       github.com rewritten to HTTPS, because the run has no SSH keys.
    """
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


def run_claude_process(
    command: list[str], env: dict[str, str], *, timeout_s: float | None = None
) -> ClaudeOutput:
    """Run the Claude Code command with exactly env (see minimal_env) and return what it left.

    timeout_s stops the process after that many seconds (the review on GitHub); None waits for it to
    end. Its error text is printed with the run's own tokens masked, and is also returned, so a
    caller can tell why it failed.

    How:
    1. run it without a shell, reading both outputs as UTF-8, not the Windows code page;
    2. a missing `claude` program gives empty output and a message, so harness-step reports
       "no result message" instead of a traceback;
    3. past timeout_s, subprocess kills the process; whatever it printed so far is kept (Python
       gives it as bytes or text depending on the platform, so both are read);
    4. log the masked error text as a warning (shown on stderr), and return the three parts.
    """
    timed_out = False
    try:
        completed = subprocess.run(  # noqa: S603 (fixed command, no shell)
            command, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
            check=False, timeout=timeout_s,
        )  # fmt: skip
        stdout, stderr = completed.stdout, completed.stderr
    except FileNotFoundError:
        log.warning("Claude Code (`claude`) is not on PATH.")
        return ClaudeOutput(stdout="", stderr="")
    except subprocess.TimeoutExpired as stopped:
        timed_out = True
        stdout, stderr = _text(stopped.stdout), _text(stopped.stderr)
    if stderr:
        # The run's own tokens are masked by value too, whatever their shape.
        known = tuple(env[name] for name in ("GH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN") if name in env)
        stderr = mask(stderr, known=known)
        log.warning("%s", stderr)
    return ClaudeOutput(stdout=stdout, stderr=stderr, timed_out=timed_out)


def _text(value: str | bytes | None) -> str:
    """Partial output from a stopped process as text: TimeoutExpired holds bytes, text or None."""
    if value is None:
        return ""
    return value.decode("utf-8", errors="replace") if isinstance(value, bytes) else value


def run_claude(command: list[str], env: dict[str, str]) -> str:
    """run_claude_process with no time limit, returning only the output; harness-step uses it."""
    return run_claude_process(command, env).stdout
