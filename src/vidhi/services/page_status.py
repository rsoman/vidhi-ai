"""The harness's own step that marks the product page rows a PR delivers as built."""

from vidhi.core.ac_coverage import SPEC_FILE
from vidhi.core.context import PrContext
from vidhi.core.github import GitHub, GitHubError
from vidhi.core.outcome import Outcome
from vidhi.core.page_status import mark_built
from vidhi.core.run_record import Usage, format_record
from vidhi.core.steps import HARNESS_ROLE, PAGE_STATUS
from vidhi.services.page_criteria import PAGES_FOLDER
from vidhi.services.ticket_totals import post_run_record


def run_page_status(
    context: PrContext[GitHub], pr: int, outcome: Outcome, *, round_number: int
) -> Outcome:
    """Change the rows in one commit on the PR's branch, and post a run record. No Claude runs."""
    github, project = context.github, context.project
    pull = github.pull_request(pr)
    if pull.head_repo != pull.base_repo:
        outcome.warn(f"PR {pr} comes from a fork, so the harness does not write to its branch.")
        outcome.code = 1
        return outcome
    paths = [p for p in github.folder_files(PAGES_FOLDER, pull.head_sha) if p.endswith(".md")]
    pages = {path: github.file_text(path, pull.head_sha) or "" for path in paths}
    names = [SPEC_FILE.match(path) for path in github.changed_files(pr)]
    specs = sorted({name.group(1) for name in names if name})
    result = mark_built(pages, specs=specs, bug=github.issue_closed_by(pr))
    said = "No row changed."
    if result.changed:
        ids = ", ".join(result.changed)
        message = f"Page status: {ids} built"
        try:
            github.commit_files(pull.head_ref, pull.head_sha, result.pages, message)
        except GitHubError as error:
            outcome.warn(f"The harness could not mark {ids} as built on PR {pr}: {error}")
            outcome.code = 1
            return outcome
        said = f"Marked as built: {ids}."
    if result.notes:
        github.create_comment(pr, "\n\n".join(result.notes))
    outcome.say(said)
    record = format_record(
        project,
        role=HARNESS_ROLE,
        step=PAGE_STATUS,
        round_number=round_number,
        harness="none",
        head=pull.head_sha,
        usage=Usage(0, 0, 0, 0, 0, 0, 0.0),
        outcome="ok",
    )
    summary, marker = record.split("\n", 1)
    post_run_record(context, pr, f"{summary} No Claude run. {said}\n{marker}", outcome)
    return outcome
