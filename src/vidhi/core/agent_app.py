"""The agent App a project's team works under: what it may do and how it is described to GitHub."""

from collections.abc import Mapping

# What the App may do, by GitHub's own names. The setup guide lists the same.
PERMISSIONS: dict[str, str] = {
    "contents": "write",
    "issues": "write",
    "pull_requests": "write",
    "checks": "read",
    "actions": "read",
    "metadata": "read",
}
_LABELS = {
    "contents": "Contents",
    "issues": "Issues",
    "pull_requests": "Pull requests",
    "checks": "Checks",
    "actions": "Actions",
    "metadata": "Metadata",
}
_LEVELS = {"read": 1, "write": 2, "admin": 3}


def manifest(name: str, homepage: str, redirect_url: str) -> dict[str, object]:
    """The filled-in description of a new App. With no webhook named, the App has none."""
    return {
        "name": name,
        "url": homepage,
        "redirect_url": redirect_url,
        "public": False,
        "default_permissions": PERMISSIONS,
    }


def app_name(account: str) -> str:
    """The suggested name. GitHub allows 34 characters, and the owner can change it."""
    return f"{account[:28]}-vidhi"


def lacking(granted: Mapping[str, str]) -> tuple[str, ...]:
    """The permissions the harness needs that the App was not given, in plain words."""
    return tuple(
        _words(name, level)
        for name, level in PERMISSIONS.items()
        if _LEVELS.get(granted.get(name, ""), 0) < _LEVELS[level]
    )


def manual_values(name: str, homepage: str) -> str:
    """What to enter on GitHub to create the App by hand."""
    permissions = "\n".join(
        f"  {_LABELS[key]}: {'read and write' if level == 'write' else level}"
        for key, level in PERMISSIONS.items()
    )
    return (
        f"Name: {name}\nHomepage URL: {homepage}\nWebhook: untick Active.\n"
        f"Repository permissions:\n{permissions}\n"
        "Where it can be installed: Only on this account."
    )


def _words(name: str, level: str) -> str:
    """One permission as GitHub's page names it."""
    return f"{_LABELS[name]} ({'read and write' if level == 'write' else level})"
