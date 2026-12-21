"""Reading what Claude Code printed during a team run.

Claude Code prints one JSON message per line. The first line says which plugins were loaded. The
last text is what the team said before it stopped.
"""

import json
from typing import Any, cast

from vidhi.core.secret_scan import mask

# The longest last message we show, so a long message cannot flood a public log.
CAP = 2000
LAST_WORDS_PREFIX = "The team's last message:"


def _messages(output: str) -> list[dict[str, Any]]:
    """Every line that is a JSON object, in order. Other lines are skipped."""
    messages: list[dict[str, Any]] = []
    for line in output.splitlines():
        try:
            message: Any = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(message, dict):
            messages.append(cast(dict[str, Any], message))
    return messages


def _session_info(output: str) -> dict[str, Any] | None:
    """What Claude Code said about the session when it started (model, plugins, tools), or None
    if it never started."""
    for message in _messages(output):
        if message.get("type") == "system" and message.get("subtype") == "init":
            return message
    return None


def session_started(output: str) -> bool:
    """True when Claude Code started a session."""
    return _session_info(output) is not None


def loaded_plugins(output: str) -> tuple[str, ...]:
    """The names of the plugins the session loaded. Empty if it never started."""
    info = _session_info(output) or {}
    plugins = info.get("plugins")
    if not isinstance(plugins, list):
        return ()
    names = [cast(dict[str, Any], plugin).get("name") for plugin in cast(list[Any], plugins)]
    return tuple(str(name) for name in names if name)


def last_words(output: str) -> str | None:
    """What the team said last: the final result, or else its last message. None if nothing."""
    messages = _messages(output)
    for message in reversed(messages):
        result = str(message.get("result") or "").strip()
        if message.get("type") == "result" and result:
            return result
    for message in reversed(messages):
        if message.get("type") == "assistant":
            text = _text_of(message)
            if text:
                return text
    return None


def _text_of(message: dict[str, Any]) -> str:
    """The written text of one assistant message, leaving out tool calls."""
    content = cast(dict[str, Any], message.get("message") or {}).get("content")
    if not isinstance(content, list):
        return ""
    parts = [cast(dict[str, Any], part) for part in cast(list[Any], content)]
    texts = [str(part.get("text") or "").strip() for part in parts if part.get("type") == "text"]
    return "\n".join(text for text in texts if text)


def shown_last_words(text: str | None, *, known: tuple[str, ...]) -> str:
    """The last message, safe to show anywhere: secrets hidden first, then shortened."""
    if text is None or not text.strip():
        return f"{LAST_WORDS_PREFIX} none (the run ended with no message from the team)."
    # Hide secrets before shortening, so a cut never leaves half a secret behind.
    safe = mask(text.strip(), known=known)
    if len(safe) > CAP:
        safe = safe[:CAP] + f" [cut: the message was longer than {CAP} characters]"
    return f"{LAST_WORDS_PREFIX}\n{safe}"
