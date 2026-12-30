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
from vidhi.core.markers import read_markers
from vidhi.core.plan_gate import revision_requests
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
    said = _said(context, comments, work)
    if not said:
        return [NOT_SAID]
    start = _start(repo, work)
    files = run_git(repo, "diff", "--name-only", start).splitlines()
    if said.startswith(IMPOSSIBLE):
        return _impossible_problems(said, files)
    # After "none" the rest of the words only explain.
    named = set[int]() if said.startswith("none") else _named(said)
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
    if work is None or not changed_criteria(repo, _start(repo, work)):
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
    return work is not None and _said(context, comments, work).startswith(IMPOSSIBLE)


def ask_for_what_is_needed(context: PrContext[GitHub], pr: int) -> None:
    """When the change could not be made, wait for the owner instead of building the old plan."""
    comments = context.github.comments(pr)
    if not _last_said(context, comments).startswith(IMPOSSIBLE):
        return
    context.github.add_labels(pr, [NEEDS_HUMAN_LABEL])
    note = (
        "The change could not be made; why is written above. Comment `/revise-plan` with another "
        "way, or `/run-next` to go on with what you approved."
    )
    post_team(context.github, pr, your_turn(note))


def revision_reply(
    context: PrContext[GitHub], pr: int, waiting: tuple[Comment, ...], word: str
) -> str:
    """The words that answer a request to revise."""
    names = ", ".join(sorted({comment.author for comment in waiting}))
    said = _last_said(context, context.github.comments(pr))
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


def _start(repo: Path, work: Work) -> str:
    """The commit the change started from, or the newest one when it is gone."""
    try:
        return commit_id(repo, work.commit)
    except ValueError:
        return commit_id(repo, "HEAD")


def _text_now(repo: Path, path: str) -> str:
    """The file's text in the checkout, "" when it is not there."""
    return (repo / path).read_text(encoding="utf-8") if (repo / path).is_file() else ""


def _last_said(context: PrContext[GitHub], comments: list[Comment]) -> str:
    """What the team wrote under the heading since the latest change began, "" before any."""
    project = context.project.id
    began = [
        c.id
        for c in comments
        if c.author in context.trusted and read_markers(c.body, kind="plan-work", project=project)
    ]
    return _said(context, comments, Work(max(began), "")) if began else ""


def _said(context: PrContext[GitHub], comments: list[Comment], work: Work) -> str:
    """What the team wrote under the heading since the work began, in lower case."""
    texts = [c.body for c in comments if c.id > work.comment and c.author in context.trusted]
    said = next((answer(t, HEADING) for t in reversed(texts) if answer(t, HEADING)), "")
    return said.replace("`", "").replace("*", "").strip().lower()


def _text_at(repo: Path, commit: str, path: str) -> str:
    """The file's text at this commit, "" when it was not there."""
    if not run_git(repo, "ls-tree", "--name-only", commit, "--", path).strip():
        return ""
    return run_git(repo, "show", f"{commit}:{path}")


def _criteria(text: str) -> dict[int, str]:
    """Each criterion's words by its number, with single spaces."""
    return {number: " ".join(words.split()) for number, words in criterion_blocks(text).items()}
