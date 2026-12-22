"""Passes an AI-built PR only when a walkthrough exists for its latest commit."""

from vidhi.core.constants import AI_BUILT_LABEL
from vidhi.core.github import GitHub
from vidhi.core.markers import read_markers
from vidhi.core.outcome import Outcome

CONTEXT = "harness/walkthrough"


def check_walkthrough(github: GitHub, *, pr: int, project: str, trusted: frozenset[str]) -> Outcome:
    """Post whether the PR's latest commit has a walkthrough."""
    pull = github.pull_request(pr)
    if AI_BUILT_LABEL not in pull.labels:
        return _report(github, pull.head_sha, True, f"Not {AI_BUILT_LABEL}: no walkthrough needed.")
    heads = {
        str(marker.fields["head"])
        for comment in github.comments(pr)
        if comment.author in trusted
        for marker in read_markers(comment.body, kind="walkthrough", project=project)
    }
    if pull.head_sha in heads:
        return _report(github, pull.head_sha, True, f"Walkthrough found for {pull.head_sha[:7]}.")
    message = (
        f"No walkthrough for head {pull.head_sha[:7]}. Run /vidhi:walkthrough {pr} after the push."
    )
    return _report(github, pull.head_sha, False, message)


def _report(github: GitHub, sha: str, passed: bool, message: str) -> Outcome:
    """Post the result on the commit and return it."""
    github.create_status(
        sha, state="success" if passed else "failure", context=CONTEXT, description=message
    )
    outcome = Outcome(code=0 if passed else 1)
    if passed:
        outcome.say(message)
    else:
        outcome.warn(message)
    return outcome
