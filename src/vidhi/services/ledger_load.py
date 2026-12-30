"""Reads the findings list of a PR."""

from vidhi.core.github import GitHub
from vidhi.core.ledger import Ledger
from vidhi.core.project import Project


def load_ledger(github: GitHub, project: Project, pr: int) -> Ledger:
    """This project's findings list on the PR, or an empty one."""
    for _, body in github.list_comments(pr):
        ledger = Ledger.from_comment(body, project=project.id)
        if ledger is not None:
            return ledger
    return Ledger()
