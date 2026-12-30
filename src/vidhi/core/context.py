"""The things every action on a PR needs, gathered into one object."""

from dataclasses import dataclass

from vidhi.core.github import GitHub
from vidhi.core.project import Project


@dataclass(frozen=True)
class PrContext[G: GitHub]:
    """The project, its GitHub client, the people who can approve, and the accounts whose records
    are believed.
    """

    project: Project
    github: G
    approvers: frozenset[str]
    trusted: frozenset[str]
    # The web address of the run that is going on, "" when there is none.
    run_url: str = ""
