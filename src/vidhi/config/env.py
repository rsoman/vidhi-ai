"""Every account list the harness reads from the environment: approvers and trusted accounts.

Why one module: the rule is that only the configuration layer reads environment variables, so the
step runner, the ledger command, the metrics and the test guard all get these lists from here
instead of each reading the environment their own way.
"""

import os
import re

from vidhi.core.constants import ACTIONS_BOT, AGENT_SLUG_VARIABLE
from vidhi.core.project import Project

# App slugs are lower-case letters, digits and hyphens, starting with a letter or digit.
SLUG = re.compile(r"[a-z0-9][a-z0-9-]*")


def trusted_accounts(project: Project) -> frozenset[str]:
    """The logins whose comments the harness trusts: every approver, the project's agent App and
    GitHub Actions.

    Why: run records, freeze points and owner commands are read from PR comments, which anyone
    with access could post; only these authors count.

    How: the approvers come from approvers(project) (spec 001 AC13 to AC15). The agent App's
    login is "<slug>[bot]" with the slug from VIDHI_AGENT_SLUG, never a fixed name, so each project
    can name its App freely. A slug GitHub could not have issued raises ValueError instead of being
    trusted.
    """
    trusted = {ACTIONS_BOT, *approvers(project)}
    slug = os.environ.get(AGENT_SLUG_VARIABLE, "")
    if slug:
        if not SLUG.fullmatch(slug):
            raise ValueError(f"{AGENT_SLUG_VARIABLE} is not a GitHub App slug: {slug!r}")
        trusted.add(f"{slug}[bot]")
    return frozenset(trusted)


def approvers(project: Project) -> frozenset[str]:
    """The logins of the project's approvers, read from the variable the settings name.

    Why: a gate passes only on a comment from a person the project names as an approver, and a
    project may name several (spec 001 AC13, AC15). A bot login can never be one, or something a
    team run posts could pass a gate (AC13). No approver means no gate passes (AC14).

    How:
    1. read the variable, with "" as the default, so an unset variable gives an empty set;
    2. split it on commas and strip the spaces around each piece;
    3. skip empty pieces, so "a,,b ," and " , ," are fine;
    4. raise ValueError naming the variable and the login if a piece ends in [bot];
    5. return the rest as a frozenset (order does not matter, and it cannot be changed later).
    """
    names = os.environ.get(project.owner_variable, "")
    stripped_names: list[str] = []
    for name in names.split(","):
        stripped = name.strip()
        # An empty string is false, so this skips the pieces around stray commas.
        if stripped:
            if stripped.endswith("[bot]"):
                raise ValueError(
                    f"{project.owner_variable} may not include a bot login: {stripped!r}"
                )
            stripped_names.append(stripped)
    return frozenset(stripped_names)
