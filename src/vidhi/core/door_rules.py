"""What may leave the container: listed websites, nothing else."""

import re
from collections.abc import Iterable

HOST_NAME = re.compile(r"[a-z0-9-]+(\.[a-z0-9-]+)*")
# Never opened as a website, listed or not.
CLAUDE_HOSTS = ("api.anthropic.com",)
# What may not appear in a reason, which ends up in a record that people read.
NOT_PLAIN = re.compile(r"[^A-Za-z0-9 _./:?=-]")


# How many refusals a run record lists.
REFUSALS_SHOWN = 5


def site_refusal(target: str, allowed: Iterable[str]) -> str:
    """Why this "host:port" may not be reached, or an empty text when it may."""
    host, _, port = target.lower().rpartition(":")
    host = host.removesuffix(".")
    if host in CLAUDE_HOSTS:
        return f"Refused website: {host}. The team's commands may not reach it."
    named = HOST_NAME.fullmatch(host) and not host.replace(".", "").isdigit()
    listed = host in {site.lower() for site in allowed}
    if named and port == "443" and listed:
        return ""
    return (
        f"Refused website: {plain(host or target)}. If the step needs it, add it to the allowed "
        "websites in the project settings."
    )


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


def refusal_words(refused: tuple[str, ...]) -> str:
    """The first few refusals for people to read, and how many more there were."""
    if not refused:
        return ""
    more = len(refused) - REFUSALS_SHOWN
    rest = f" And {more} more." if more > 0 else ""
    return " " + " ".join(refused[:REFUSALS_SHOWN]) + rest
