"""What may leave the container: listed websites and plain calls to Claude, nothing else."""

import json
import re
from collections.abc import Iterable
from typing import Any, cast

MODEL_PATHS = ("/v1/messages", "/v1/messages/count_tokens")
HOST_NAME = re.compile(r"[a-z0-9-]+(\.[a-z0-9-]+)*")
REQUEST_FIELDS = frozenset(
    {
        "context_management",
        "max_tokens",
        "messages",
        "metadata",
        "model",
        "output_config",
        "stop_sequences",
        "stream",
        "system",
        "temperature",
        "thinking",
        "tool_choice",
        "tools",
        "top_k",
        "top_p",
    }
)
BLOCK_KINDS = frozenset(
    {
        "document",
        "image",
        "redacted_thinking",
        "text",
        "thinking",
        "tool_reference",
        "tool_result",
        "tool_use",
    }
)
SENT_AS_DATA = ("base64", "text", "content")
# Never opened as a website, or calls could go past every rule about them.
CLAUDE_HOSTS = ("api.anthropic.com",)
# What may not appear in a reason, which ends up in a record that people read.
NOT_PLAIN = re.compile(r"[^A-Za-z0-9 ._/:?=-]")


# How many refusals a run record lists.
REFUSALS_SHOWN = 5


class Refused(Exception):
    """Why a request is not passed on."""


def site_refusal(target: str, allowed: Iterable[str]) -> str:
    """Why this "host:port" may not be reached, or an empty text when it may."""
    host, _, port = target.lower().rpartition(":")
    host = host.removesuffix(".")
    named = HOST_NAME.fullmatch(host) and not host.replace(".", "").isdigit()
    listed = host in {site.lower() for site in allowed} and host not in CLAUDE_HOSTS
    if named and port == "443" and listed:
        return ""
    return (
        f"Refused website: {plain(host or target)}. If the step needs it, add it to the allowed "
        "websites in the project settings."
    )


def is_claude(target: str) -> bool:
    """Whether "host:port" names the Claude service."""
    return target.lower().rpartition(":")[0].removesuffix(".") in CLAUDE_HOSTS


def plain_refusal(target: str, allowed: Iterable[str]) -> str:
    """Why a request that asks the proxy to fetch something itself is refused."""
    if not target.lower().startswith("http://"):
        return f"Refused: {plain(target.partition('?')[0])}."
    host = re.split(r"[/?#:]", target[len("http://") :])[0]
    if site_refusal(f"{host}:443", allowed):
        return site_refusal(f"{host}:443", allowed)
    return (
        f"Refused website: {plain(host.lower())} over plain http. Only https addresses are allowed."
    )


def plain(text: str) -> str:
    """The text made safe to show: short, one line, and nothing that acts as markup."""
    return NOT_PLAIN.sub("?", text)[:100]


def model_refusal(method: str, path: str, body: bytes) -> str:
    """Why this call to the Claude service is not passed on, or an empty text when it is."""
    if method != "POST" or path.partition("?")[0] not in MODEL_PATHS:
        return f"Refused call to Claude: {plain(method)} {plain(path.partition('?')[0])}."
    try:
        check_request(json.loads(body.decode("utf-8"), object_pairs_hook=fields_once))
    except Refused as refused:
        return f"Refused request to Claude: {refused}."
    except (ValueError, RecursionError):
        return "Refused request to Claude: it cannot be read."
    return ""


def fields_once(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """An object from a request, refused when a name is given twice."""
    found = dict(pairs)
    if len(found) != len(pairs):
        raise Refused("a name is given twice")
    return found


def check_request(request: object) -> None:
    """Check the fields, tools, instructions and messages of one request."""
    fields = as_object(request)
    unknown = sorted(set(fields) - REQUEST_FIELDS)
    if unknown:
        raise Refused(f"the field {plain(unknown[0])} is not allowed")
    for tool in as_list(fields.get("tools", [])):
        kind = as_object(tool).get("type", "custom")
        if kind != "custom":
            raise Refused(f"the tool kind {plain(str(kind))} is not allowed")
    check_content(fields.get("system", ""))
    for message in as_list(fields.get("messages", [])):
        check_content(as_object(message).get("content", ""))


def check_content(content: object) -> None:
    """Check text or a list of blocks, and whatever the blocks hold."""
    if isinstance(content, str):
        return
    for item in as_list(content):
        block = as_object(item)
        kind = block.get("type")
        if not isinstance(kind, str) or kind not in BLOCK_KINDS:
            raise Refused(f"content of the kind {plain(str(kind))} is not allowed")
        if kind == "tool_result":
            check_content(block.get("content", ""))
        if "source" in block:
            check_source(as_object(block["source"]))


def check_source(source: dict[str, Any]) -> None:
    """Refuse a picture or file that the service would have to go and get."""
    if source.get("type") not in SENT_AS_DATA:
        raise Refused("a picture or file must be sent as data, not by address")
    if source.get("type") == "content":
        check_content(source.get("content", ""))


def as_object(value: object) -> dict[str, Any]:
    """The value as an object, refused when it is something else."""
    if not isinstance(value, dict):
        raise Refused("it is not shaped like a request")
    return cast("dict[str, Any]", value)


def as_list(value: object) -> list[object]:
    """The value as a list, refused when it is something else."""
    if not isinstance(value, list):
        raise Refused("it is not shaped like a request")
    return cast("list[object]", value)


def refusal_words(refused: tuple[str, ...]) -> str:
    """The first few refusals for people to read, and how many more there were."""
    if not refused:
        return ""
    more = len(refused) - REFUSALS_SHOWN
    rest = f" And {more} more." if more > 0 else ""
    return " " + " ".join(refused[:REFUSALS_SHOWN]) + rest
