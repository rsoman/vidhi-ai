"""What every operation on a PR works with: the project, the GitHub client and who counts.

Why one object: running a step, a review, the test guard and the ledger commands all need the same
four things, and passing them one by one made every signature long and let a caller forget one.
Built once by the command that starts the work (vidhi.cli), then handed down unchanged.
"""

from dataclasses import dataclass

from vidhi.core.github import GitHub
from vidhi.core.project import Project


@dataclass(frozen=True)
class PrContext[G: GitHub]:
    """The project, its GitHub client, and the logins that count for it.

    approvers are the people whose own comments pass a gate or rule on a finding (none means no
    gate passes). trusted are the accounts whose run records and replies the harness believes
    (the agent App and the workflow bot). G is the kind of GitHub client: the review needs one
    that can also read label events.
    """

    project: Project
    github: G
    approvers: frozenset[str]
    trusted: frozenset[str]
