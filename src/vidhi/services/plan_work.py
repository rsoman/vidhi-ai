"""A plan run that may change the spec: notes where it began, checks that what it says about the
criteria is what it did, and lapses the plan approval when a criterion changed.
"""

import re
from pathlib import Path

from vidhi.adapters.git import commit_id, run_git
from vidhi.core.ac_coverage import criterion_blocks
from vidhi.core.choices import Work, answer_owed, open_work
from vidhi.core.constants import NEEDS_HUMAN_LABEL
from vidhi.core.context import PrContext
from vidhi.core.github import Comment, GitHub
from vidhi.core.plan_gate import revision_requests
from vidhi.core.run_record import read_run_records
from vidhi.core.team_message import working, your_turn
from vidhi.core.written_answers import answer
from vidhi.services.plan_refusal import PLANS_FOLDER
from vidhi.services.team_post import post_team

HEADING = "Criteria affected"
NOT_SAID = "The plan does not say which criteria the change affects. Run the step again."
IMPOSSIBLE = "not possible"


def work_on(context: PrContext[GitHub], comments: list[Comment]) -> Work | None:
    """The spec change on this PR that no finished plan run has closed."""
    return open_work(comments, project=context.project.id, trusted=context.trusted)


def start_work(context: PrContext[GitHub], pr: int, repo: Path, *, part_answered: bool) -> None:
    """Note the commit a plan run starts from, when it has a reason to change the spec."""
    project, trusted, approvers = context.project.id, context.trusted, context.approvers
    comments = context.github.comments(pr)
    revising = revision_requests(
        comments, project=project, trusted=trusted, approvers=approvers
    ).waiting
    answered = answer_owed(comments, project=project, trusted=trusted, approvers=approvers)
    if work_on(context, comments) or not (part_answered or revising or answered):
        return
    marker = f"<!-- harness-plan-work v1 project={project} commit={commit_id(repo, 'HEAD')} -->"
    post_team(context.github, pr, working(f"This plan run may change the spec.\n{marker}"))


def changed_criteria(repo: Path, commit: str) -> set[int]:
    """The numbers of the criteria that read differently now than at this commit."""
    changed: set[int] = set()
    for path in run_git(repo, "diff", "--name-only", commit, "--", "specs/").splitlines():
        before = _criteria(_text_at(repo, commit, path))
        now = _criteria(
            (repo / path).read_text(encoding="utf-8") if (repo / path).is_file() else ""
        )
        changed |= {n for n in before.keys() | now.keys() if before.get(n) != now.get(n)}
    return changed


def criteria_problems(
    context: PrContext[GitHub], pr: int, repo: Path, *, dropping: bool
) -> list[str]:
    """What the run says about the criteria that does not fit what it changed."""
    comments = context.github.comments(pr)
    work = work_on(context, comments)
    if work is None:
        return []
    said = _this_run(context, comments, work)
    if not said:
        return [NOT_SAID]
    start = _start(repo, work)
    if start is None:
        # Nothing to compare with, so both approvals are asked again.
        return []
    files = run_git(repo, "diff", "--name-only", start).splitlines()
    if said.startswith(IMPOSSIBLE):
        return _impossible_problems(said, files)
    # After "none" the rest of the words only explain.
    named = set[int]() if said.startswith("none") else _named(re.sub(r"\([^)]*\)", "", said))
    if not named and not said.startswith("none"):
        return [NOT_SAID]
    changed = changed_criteria(repo, start)
    problems = [f"The plan names AC{n} as affected but did not change it." for n in named - changed]
    problems += [f"The plan changed AC{n} and does not name it." for n in changed - named]
    if not named and not dropping and any(p.startswith("specs/") for p in files):
        problems.append('The plan says "none" for the criteria, but it changed the spec.')
    if _review_line_changed(repo, start, files):
        problems.append("The plan step may not change whether the plan needs review.")
    if changed and not any(p.startswith("docs/product/") for p in files):
        problems.append("The plan changed a criterion and no product page.")
    return problems


def note_changed_criteria(context: PrContext[GitHub], pr: int, repo: Path) -> None:
    """Say, once for each run, that a criterion changed, however the run ended."""
    project = context.project.id
    comments = context.github.comments(pr)
    work = work_on(context, comments)
    if work is None:
        return
    start = _start(repo, work)
    if start is not None and not changed_criteria(repo, start):
        return
    marker = f"<!-- harness-plan-lapse v1 project={project} -->"
    if any(marker in c.body for c in comments if c.id > work.comment):
        return
    note = "A criterion changed, so approve the spec and then the plan again."
    post_team(context.github, pr, working(f"{note}\n{marker}"))


def nothing_to_plan(context: PrContext[GitHub], pr: int) -> bool:
    """Whether the run could not make the change and there is no plan yet to check."""
    if any(path.startswith(PLANS_FOLDER) for path in context.github.changed_files(pr)):
        return False
    comments = context.github.comments(pr)
    work = work_on(context, comments)
    return work is not None and _this_run(context, comments, work).startswith(IMPOSSIBLE)


def ask_for_what_is_needed(context: PrContext[GitHub], pr: int) -> None:
    """When this run could not make the change, wait for the owner instead of building the old
    plan. Called before the run is recorded."""
    comments = context.github.comments(pr)
    work = work_on(context, comments)
    if work is None or not _this_run(context, comments, work).startswith(IMPOSSIBLE):
        return
    planned = any(p.startswith(PLANS_FOLDER) for p in context.github.changed_files(pr))
    way = (
        "`/revise-plan` with another way, or `/run-next` to go on with what you approved"
        if planned
        else "`/run-next` with another way"
    )
    context.github.add_labels(pr, [NEEDS_HUMAN_LABEL])
    note = f"The change could not be made; why is written above. Comment {way}."
    post_team(context.github, pr, your_turn(note))


def revision_reply(
    context: PrContext[GitHub], pr: int, waiting: tuple[Comment, ...], word: str
) -> str:
    """The words that answer a request to revise."""
    names = ", ".join(sorted({comment.author for comment in waiting}))
    comments = context.github.comments(pr)
    runs = [0, 0, *_plan_runs(context, comments)]
    said = _said(context, comments, runs[-2])
    if said.startswith(IMPOSSIBLE):
        return f"The plan could not do what `{word}` from {names} asked, and says why above."
    return f"The plan answers `{word}` from {names}."


def _named(said: str) -> set[int]:
    """The criteria named in what was said."""
    return {int(n) for n in re.findall(r"\bac(\d+)\b", said)}


def _impossible_problems(said: str, files: list[str]) -> list[str]:
    """What is wrong with a run that says the change is not possible."""
    if not said.removeprefix(IMPOSSIBLE).strip(" :.,"):
        return ["The plan says the change is not possible and not what it needs from you."]
    return [f"The plan says the change is not possible, but it changed {p}." for p in files]


def _review_line_changed(repo: Path, start: str, files: list[str]) -> bool:
    """Whether a spec now says something else about its plan needing review."""
    return any(
        _review_line(_text_at(repo, start, path)) != _review_line(_text_now(repo, path))
        for path in files
        if path.startswith("specs/")
    )


def _review_line(text: str) -> str:
    """The line of a spec that says whether its plan needs review."""
    return next((line.strip() for line in text.splitlines() if "**Plan review:**" in line), "")


def _start(repo: Path, work: Work) -> str | None:
    """The commit the change started from, None when it is gone."""
    try:
        return commit_id(repo, work.commit)
    except ValueError:
        # For example after a force push.
        return None


def _text_now(repo: Path, path: str) -> str:
    """The file's text in the checkout, "" when it is not there."""
    return (repo / path).read_text(encoding="utf-8") if (repo / path).is_file() else ""


def _said(context: PrContext[GitHub], comments: list[Comment], since: int) -> str:
    """What the team wrote about the criteria after this comment, in lower case."""
    texts = [c.body for c in comments if c.id > since and c.author in context.trusted]
    said = next((words for words in map(_statement, reversed(texts)) if words), "")
    return said.replace("`", "").replace("*", "").strip().lower()


def _statement(text: str) -> str:
    """The words on the line of the heading, or else under it. A bare "not possible" goes on
    below."""
    line = re.search(rf"^#+[ \t]+{HEADING}:[ \t]*(\S.*)$", text, re.MULTILINE | re.IGNORECASE)
    if not line:
        return answer(text, HEADING)
    said = line.group(1)
    if said.strip(" :*`.").lower() != IMPOSSIBLE:
        return said
    return f"{said}\n{answer(text, HEADING)}".strip()


def _plan_runs(context: PrContext[GitHub], comments: list[Comment]) -> list[int]:
    """The ids of the records of the plan runs, however they ended, oldest first."""
    project, trusted = context.project.id, context.trusted
    return [
        comment.id
        for comment in comments
        for record in read_run_records([comment], project=project, trusted=trusted)
        if record.fields["step"] == "plan"
    ]


def _this_run(context: PrContext[GitHub], comments: list[Comment], work: Work) -> str:
    """What the run that is going on said, "" when it said nothing yet."""
    since = max([work.comment, *_plan_runs(context, comments)])
    return _said(context, comments, since)


def _text_at(repo: Path, commit: str, path: str) -> str:
    """The file's text at this commit, "" when it was not there."""
    if not run_git(repo, "ls-tree", "--name-only", commit, "--", path).strip():
        return ""
    return run_git(repo, "show", f"{commit}:{path}")


def _criteria(text: str) -> dict[int, str]:
    """Each criterion's words by its number, with single spaces."""
    return {number: " ".join(words.split()) for number, words in criterion_blocks(text).items()}
