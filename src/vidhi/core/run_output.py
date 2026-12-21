"""What a team run's output says about the run itself: which plugins it loaded, and its last words.

Why: Claude Code prints one JSON object per line (stream-json). Its first line, the session's
init, lists the plugins it loaded, which tells the harness whether the guard and the team's rules
were there. Its last text is what the team said before it stopped, which is often the only clue to
why a run did not finish when no transcript may be kept (a public repository on GitHub).
"""

import json
from typing import Any, cast

from vidhi.core.secret_scan import mask

# The most of the team's last message the harness shows, in characters, so a long message cannot
# flood a public log. The owner set the number with the spec.
CAP = 2000
# How the shown message starts, so a caller can tell it apart from a step's own error lines.
LAST_WORDS_PREFIX = "The team's last message:"


def _messages(stdout: str) -> list[dict[str, Any]]:
    """Every line of the output that is a JSON object, in order; anything else is skipped."""
    found: list[dict[str, Any]] = []
    for line in stdout.splitlines():
        try:
            data: Any = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict):
            found.append(cast(dict[str, Any], data))
    return found


def session_started(stdout: str) -> bool:
    """Whether Claude Code started a session at all: the output holds its init line."""
    return any(
        message.get("type") == "system" and message.get("subtype") == "init"
        for message in _messages(stdout)
    )


def loaded_plugins(stdout: str) -> tuple[str, ...]:
    """The names of the plugins the run loaded, from its init line; empty when there is none.

    Why empty and not an error: output with no init line (a crash before the session started, or
    text that is not stream-json) proves no plugin loaded, and the caller treats it that way.
    """
    for message in _messages(stdout):
        if message.get("type") == "system" and message.get("subtype") == "init":
            plugins = message.get("plugins")
            if not isinstance(plugins, list):
                return ()
            names = (cast(dict[str, Any], p).get("name") for p in cast(list[Any], plugins))
            return tuple(str(name) for name in names if name)
    return ()


def last_words(stdout: str) -> str | None:
    """The team's last message: the text of the run's result line, or else the text of its last
    assistant message, or None when it said nothing.

    How: the result line wins, because Claude Code puts the final answer there; a run stopped
    before it ended (a time limit, a crash) has no result line, so the last assistant text is
    read instead, joining that message's text parts.
    """
    messages = _messages(stdout)
    for message in reversed(messages):
        if message.get("type") == "result" and str(message.get("result") or "").strip():
            return str(message["result"])
    for message in reversed(messages):
        if message.get("type") != "assistant":
            continue
        content = cast(dict[str, Any], message.get("message") or {}).get("content")
        if not isinstance(content, list):
            continue
        parts = [cast(dict[str, Any], part) for part in cast(list[Any], content)]
        texts = [str(part.get("text") or "") for part in parts if part.get("type") == "text"]
        text = "\n".join(t for t in texts if t.strip())
        if text:
            return text
    return None


def shown_last_words(text: str | None, *, known: tuple[str, ...]) -> str:
    """The line the harness may write about the team's last message, safe for a public log.

    How, in this order so nothing unsafe is ever produced:
    1. no message (None or blank) gives a line that says there was none;
    2. mask every value that looks like a secret, and every known value (the run's own tokens);
    3. cut what is left to CAP characters and say that it was cut. Masking comes first, so a cut
       can never leave half a secret that the patterns no longer recognise.
    """
    if text is None or not text.strip():
        return f"{LAST_WORDS_PREFIX} none (the run ended with no message from the team)."
    safe = mask(text.strip(), known=known)
    if len(safe) > CAP:
        safe = safe[:CAP] + f" [cut: the message was longer than {CAP} characters]"
    return f"{LAST_WORDS_PREFIX}\n{safe}"
