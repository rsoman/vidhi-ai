"""Which plan files belong to a PR, and whether they still read as they did at a commit."""

from functools import cache

from vidhi.core.ac_coverage import SPEC_FILE
from vidhi.core.context import PrContext
from vidhi.core.github import GitHub
from vidhi.core.plan_standing import Same
from vidhi.services.plan_refusal import PLANS_FOLDER


def same_as_now(context: PrContext[GitHub], pr: int) -> Same:
    """A check of whether the PR's plan files at a commit read as they do now."""
    github = context.github

    @cache
    def same(commit: str, recorded: tuple[str, ...]) -> bool:
        head = github.pull_request(pr).head_sha
        if commit == head:
            return True
        paths = {*plan_paths(github, pr, head), *recorded}
        if not paths:
            folder = PLANS_FOLDER
            paths = {*github.folder_files(folder, commit), *github.folder_files(folder, head)}
        return all(github.file_text(p, commit) == github.file_text(p, head) for p in paths)

    return same


def plan_paths(github: GitHub, pr: int, head: str) -> set[str]:
    """The plan files the PR changes, and those of the specs it changes."""
    changed = github.changed_files(pr)
    paths = {path for path in changed if path.startswith(PLANS_FOLDER)}
    specs = [found.group(1) for path in changed if (found := SPEC_FILE.match(path))]
    if specs:
        names = tuple(f"{PLANS_FOLDER}{number}-" for number in specs)
        paths |= {p for p in github.folder_files(PLANS_FOLDER, head) if p.startswith(names)}
    return paths
