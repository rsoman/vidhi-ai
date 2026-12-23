"""Passes the walkthrough check of earlier versions, which some projects still require."""

from vidhi.core.github import GitHub
from vidhi.core.outcome import Outcome

CONTEXT = "harness/walkthrough"


def check_walkthrough(github: GitHub, *, pr: int) -> Outcome:
    """Pass the check that earlier versions required, so that no PR waits for it."""
    head = github.pull_request(pr).head_sha
    return _report(
        github, head, True, "The walkthrough is not needed: comment /walkthrough to ask for one."
    )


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
