"""Finds the open pull request that brings the harness's files."""

from dataclasses import dataclass
from typing import Any, Protocol, cast

from vidhi.adapters.github_cli import Gh, reason
from vidhi.core.project import SETTINGS_FILE
from vidhi.services.setup_files import SetupError


class Source(Protocol):
    """What is needed to look: GitHub and the repository's name."""

    gh: Gh

    @property
    def repository(self) -> str:
        """owner/name of the project on GitHub."""
        ...


@dataclass(frozen=True)
class Pull:
    """An open pull request."""

    number: int
    url: str
    branch: str


def open_setup_pull(source: Source) -> Pull | None:
    """The open pull request that brings the settings file. Only one made on a branch of this
    repository counts, so a stranger's is never offered."""
    repository = source.repository
    listed = source.gh.api("GET", f"repos/{repository}/pulls?state=open&per_page=100")
    if not listed.ok:
        raise SetupError(f"Could not list the pull requests: {reason(listed)}")
    for pull in cast(list[dict[str, Any]], listed.data or []):
        head = cast(dict[str, Any], pull.get("head") or {})
        origin = cast(dict[str, Any], head.get("repo") or {})
        if str(origin.get("full_name", "")).lower() != repository.lower():
            continue
        number = int(pull["number"])
        files = source.gh.api("GET", f"repos/{repository}/pulls/{number}/files?per_page=100")
        names = [str(item.get("filename")) for item in cast(list[dict[str, Any]], files.data or [])]
        if SETTINGS_FILE.as_posix() in names:
            return Pull(number, str(pull.get("html_url", "")), str(head.get("ref", "")))
    return None
