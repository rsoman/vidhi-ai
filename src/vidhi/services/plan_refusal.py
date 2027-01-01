"""Says on the PR what stops a plan, and which parts a plan is missing."""

import re
import subprocess
from pathlib import Path

from vidhi.adapters.git import run_git
from vidhi.config.env import generic_dir, settings_folder
from vidhi.core.ac_coverage import SPEC_FILE
from vidhi.core.commands import RUN_NEXT
from vidhi.core.context import PrContext
from vidhi.core.document_parts import LONG_PAGE, plan_problems
from vidhi.core.github import GitHub
from vidhi.core.outcome import Outcome
from vidhi.core.plan_gate import INCOMPLETE_KIND, review_needed
from vidhi.core.project import ProjectConfigError, load_project
from vidhi.core.replan import revisions_after_tests
from vidhi.core.rules import missing_stack
from vidhi.core.team_message import your_turn

PLANS_FOLDER = "docs/plans/"


def plan_files_differ(context: PrContext[GitHub], pr: int, repo: Path) -> bool:
    """Whether the checkout's plan files differ from the PR's latest commit, or cannot be
    compared with it."""
    head = context.github.pull_request(pr).head_sha
    try:
        return bool(run_git(repo, "diff", "--name-only", head, "--", PLANS_FOLDER).strip())
    except subprocess.CalledProcessError:
        return True


# A plan is named after the number of its spec.
PLAN_FILE = re.compile(r"^docs/plans/(\d+)-[^/]*\.md$")


def note_half_plan(context: PrContext[GitHub], pr: int, repo: Path, *, before: str) -> None:
    """After a plan run that is not done, say what a plan it left half written misses."""
    changed = run_git(repo, "diff", "--name-only", before, "--", PLANS_FOLDER).split()
    missing = missing_for(context, pr, repo, changed)
    if missing:
        refuse_plan(context, pr, missing, [])


def refuse_plan(
    context: PrContext[GitHub], pr: int, missing: list[str], problems: list[str]
) -> Outcome:
    """Say on the PR what stops the plan. Missing parts also stop every approval of it."""
    blocks: list[str] = []
    if missing:
        gaps = "".join(f"{gap}. " for gap in missing)
        only_long = len(missing) == 1 and LONG_PAGE in missing[0]
        what = "Shorten it" if only_long else "Fix all"
        blocks.append(f"The plan does not count. {gaps}{what} and comment `{RUN_NEXT.word}`.")
    if problems:
        listed = "\n".join(f"- {p}" for p in problems)
        blocks.append(f"The plan is not ready for review:\n\n{listed}")
    message = "\n\n".join(blocks)
    mark = f"\n<!-- harness-{INCOMPLETE_KIND} v1 project={context.project.id} -->"
    context.github.create_comment(pr, your_turn(message) + (mark if missing else ""))
    outcome = Outcome(code=1)
    outcome.warn(message)
    return outcome


def missing_for(context: PrContext[GitHub], pr: int, repo: Path, changed: list[str]) -> list[str]:
    """What the changed plans miss, knowing whether the plan was revised after the tests."""
    asked = revisions_after_tests(
        context.github.comments(pr),
        project=context.project.id,
        trusted=context.trusted,
        approvers=context.approvers,
    )
    return missing_parts(repo, changed, redo=bool(asked))


def missing_parts(repo: Path, changed: list[str], *, redo: bool = False) -> list[str]:
    """What is wrong with the shape of the changed plans. Each is sized by its own spec."""
    found: list[tuple[str, str]] = []
    no_rules = _without_rules(repo)
    for path in dict.fromkeys(changed):
        match = PLAN_FILE.match(path)
        if match and (repo / path).is_file():
            specs = sorted((repo / "specs").glob(f"{match[1]}-*.md"))
            small = not review_needed([spec.read_text(encoding="utf-8") for spec in specs])
            text = (repo / path).read_text(encoding="utf-8")
            found += [
                (path, problem)
                for problem in plan_problems(text, small=small, no_rules=no_rules, redo=redo)
            ]
    # The file is named only when more than one plan has something missing.
    several = len({path for path, _ in found}) > 1
    return [f"{path}: {problem}" if several else problem for path, problem in found]


def _without_rules(repo: Path) -> tuple[str, ...]:
    """The project's technologies that have no rules, or none when that cannot be told."""
    generic, settings = generic_dir(), settings_folder(repo)
    if generic is None:
        return ()
    try:
        project = load_project(repo, settings=settings)
    except ProjectConfigError:
        return ()
    return tuple(missing_stack(generic, settings, project.stack))


def plan_of(repo: Path, spec: str) -> Path | None:
    """The plan file of this spec, or None when there is none."""
    found = SPEC_FILE.match(spec)
    number = found.group(1) if found else ""
    plans = sorted((repo / PLANS_FOLDER).glob(f"{number}-*.md"))
    return plans[0] if plans else None
