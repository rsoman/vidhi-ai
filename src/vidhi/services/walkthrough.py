"""The walkthrough gate behind `harness-walkthrough-check` (the command is vidhi.cli.walkthrough).

On a PR labelled owner:ai it passes only if a trusted account (an approver, the project's agent
App or GitHub Actions) posted a walkthrough marker for the PR's current head commit:
<!-- harness-walkthrough v1 project=<id> head=<full sha> -->. Any push after the walkthrough needs a
fresh one. PRs without owner:ai pass. The result is posted as the commit status
`harness/walkthrough` on the head, so a run started by the walkthrough comment itself can turn it
green. It blocks merging only once the owner marks that status required in the branch rules.
"""

from vidhi.core.constants import AI_BUILT_LABEL
from vidhi.core.github import GitHub
from vidhi.core.markers import read_markers
from vidhi.core.outcome import Outcome

CONTEXT = "harness/walkthrough"


def check_walkthrough(github: GitHub, *, pr: int, project: str, trusted: frozenset[str]) -> Outcome:
    """Post the walkthrough status for the PR's head; the outcome's code is 0 on a pass, else 1.

    How:
    1. a PR without the owner:ai label needs no walkthrough (the owner's own work): success;
    2. collect the heads named by this project's walkthrough markers in trusted comments only, so
       nobody else can turn the gate green;
    3. success when the current head is among them; otherwise failure, saying which command
       makes a fresh walkthrough.
    """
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
    """Post the result as a commit status on the head and return it as the outcome.

    A pass is a normal line and code 0; a failure is an error line and code 1.
    """
    github.create_status(
        sha, state="success" if passed else "failure", context=CONTEXT, description=message
    )
    outcome = Outcome(code=0 if passed else 1)
    if passed:
        outcome.say(message)
    else:
        outcome.warn(message)
    return outcome
