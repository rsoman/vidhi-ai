"""Reads the product pages of a base commit with git, so a bug is tied only to criteria that are
already on the default branch (the rules are in vidhi.core.page_criteria)."""

from pathlib import Path

from vidhi.adapters.git import commit_id, run_git
from vidhi.core.outcome import Outcome
from vidhi.core.page_criteria import (
    PageCriterion,
    find_criterion,
    next_id,
    read_page_criteria,
    verdict,
)

# Where product pages live in every project.
PAGES_FOLDER = "docs/product/"


def pages_at(repo: Path, base: str) -> list[tuple[str, str]]:
    """(path, text) of every Markdown page under docs/product/ as the base commit has it.

    How: `git ls-tree` lists the paths at the base; `git show` reads each one. The base is
    resolved first, so a value that looks like an option is refused.
    """
    revision = commit_id(repo, base)
    names = run_git(repo, "ls-tree", "-r", "--name-only", "-z", revision, PAGES_FOLDER)
    paths = sorted(p for p in names.split("\0") if p.endswith(".md"))
    return [(path, run_git(repo, "show", f"{revision}:{path}")) for path in paths]


def criteria_at(repo: Path, base: str) -> list[PageCriterion]:
    """Every page criterion on the base commit."""
    return [c for path, text in pages_at(repo, base) for c in read_page_criteria(text, path)]


def find(repo: Path, base: str, criterion_id: str) -> Outcome:
    """Say whether the id is a page criterion a bug can break (exit code 0), or not (1)."""
    counts, message = verdict(find_criterion(criteria_at(repo, base), criterion_id), criterion_id)
    outcome = Outcome(code=0 if counts else 1)
    outcome.say(message)
    return outcome


def free_id(repo: Path, base: str, prefix: str) -> Outcome:
    """Print the next id with this prefix that no page of the base commit uses."""
    outcome = Outcome()
    outcome.say(next_id(prefix, criteria_at(repo, base)))
    return outcome
