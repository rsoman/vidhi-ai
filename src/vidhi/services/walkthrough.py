"""harness-walkthrough-check: the walkthrough gate (spec 002 AC23), ported from Vaikhari's
harness (spec 014 AC23, plan check C22).

    uv run harness-walkthrough-check --pr <n>      (CI, through the reusable walkthrough.yml)

On a PR labelled owner:ai it passes only if a trusted account (an approver, the project's agent
App or GitHub Actions) posted a walkthrough marker for the PR's current head commit:
<!-- harness-walkthrough v1 project=<id> head=<full sha> -->. Any push after the walkthrough needs a
fresh one. PRs without owner:ai pass. The result is posted as the commit status
`harness/walkthrough` on the head, so a run started by the walkthrough comment itself can turn it
green. It blocks merging only once the owner marks that status required in the branch rules.
"""

import argparse
import sys
from pathlib import Path

from vidhi.adapters.github_rest import GitHub, GitHubError
from vidhi.core.markers import read_markers
from vidhi.core.project import ProjectConfigError, load_project

AI_LABEL = "owner:ai"
CONTEXT = "harness/walkthrough"


def check_walkthrough(github: GitHub, *, pr: int, project: str, trusted: frozenset[str]) -> int:
    """Post the walkthrough status for the PR's head; 0 if it passes, 1 if not.

    How:
    1. a PR without the owner:ai label needs no walkthrough (the owner's own work): success;
    2. collect the heads named by this project's walkthrough markers in trusted comments only, so
       nobody else can turn the gate green;
    3. success when the current head is among them; otherwise failure, saying which command
       makes a fresh walkthrough.
    """
    pull = github.pull_request(pr)
    if AI_LABEL not in pull.labels:
        return _report(github, pull.head_sha, True, f"Not {AI_LABEL}: no walkthrough needed.")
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


def _report(github: GitHub, sha: str, passed: bool, message: str) -> int:
    """Post the result as a commit status on the head, print it, and return the exit code."""
    github.create_status(
        sha, state="success" if passed else "failure", context=CONTEXT, description=message
    )
    print(message, file=sys.stdout if passed else sys.stderr)
    return 0 if passed else 1


def main() -> None:
    """Console entry point `harness-walkthrough-check --pr <n>`.

    Exit 0 when the status was posted, whatever it says: the commit status is the gate, and a red
    job on the push would stay red after the walkthrough comment turned the status green. Exit 1
    when the settings, the approvers or GitHub fail, so a broken check is never silent.
    """
    # Imported here: step pulls in the Claude runner, which this check does not need.
    from vidhi.services.run_step import client_for, trusted_accounts

    parser = argparse.ArgumentParser(prog="harness-walkthrough-check")
    parser.add_argument("--pr", type=int, required=True)
    args = parser.parse_args()
    try:
        project = load_project(Path.cwd())
        check_walkthrough(
            client_for(project),
            pr=args.pr,
            project=project.id,
            trusted=trusted_accounts(project),
        )
        code = 0
    except (ProjectConfigError, GitHubError, ValueError) as error:
        print(error, file=sys.stderr)
        code = 1
    sys.exit(code)
