"""The labels of the project on GitHub: what setup creates and what the health check says."""

from typing import Any, cast

from vidhi.adapters.github_cli import Gh, reason
from vidhi.core.labels import LABELS, missing_labels
from vidhi.services.github_settings import Change, Check

NAME = "labels"
ALL_THERE = "all there"
PAGE_SIZE = 100


class LabelsUnreadable(Exception):
    """GitHub did not list the labels, so nobody can say which are missing."""


def label_change(gh: Gh, repository: str) -> Change:
    """The change that creates every missing label. If they could not be read, only say why."""
    path = f"repos/{repository}/labels"
    try:
        missing = missing_labels(_present(gh, repository))
    except LabelsUnreadable as error:
        today = f"could not read ({error})"
        return Change(NAME, today, "no change", False, "POST", path, blocked=str(error))
    if not missing:
        return Change(NAME, ALL_THERE, "no change", True, "POST", path)
    first, *others = [{"name": name, "description": LABELS[name]} for name in missing]
    return Change(
        NAME,
        f"missing {', '.join(missing)}",
        "create the missing ones",
        False,
        "POST",
        path,
        first,
        then=tuple(("POST", path, label) for label in others),
        try_all=True,
    )


def label_check(gh: Gh, repository: str) -> Check:
    """The health check's line about the labels."""
    try:
        missing = missing_labels(_present(gh, repository))
    except LabelsUnreadable as error:
        return Check(NAME, "not checked", f"not checked, because GitHub said: {error}")
    if missing:
        detail = f"missing {', '.join(missing)}. Run `harness-init` to create them."
        return Check(NAME, "missing", detail)
    return Check(NAME, "ok", ALL_THERE)


def _present(gh: Gh, repository: str) -> list[str]:
    """The names of all labels of the repository, read page by page."""
    names: list[str] = []
    page = 1
    while True:
        path = f"repos/{repository}/labels?per_page={PAGE_SIZE}&page={page}"
        result = gh.api("GET", path)
        if not result.ok:
            raise LabelsUnreadable(reason(result))
        items = cast(list[dict[str, Any]], result.data or [])
        names += [str(item["name"]) for item in items]
        if len(items) < PAGE_SIZE:
            return names
        page += 1
