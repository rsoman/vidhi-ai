"""Says on the PR what stops a plan, and which parts a plan is missing."""

from pathlib import Path

from vidhi.adapters.git import run_git
from vidhi.core.ac_coverage import SPEC_FILE
from vidhi.core.commands import REVISE_PLAN
from vidhi.core.context import PrContext
from vidhi.core.document_parts import plan_problems
from vidhi.core.github import GitHub
from vidhi.core.outcome import Outcome
from vidhi.core.plan_gate import review_needed
from vidhi.core.plan_standing import INCOMPLETE_KIND

PLANS_FOLDER = "docs/plans/"


def note_unfinished_plan(context: PrContext[GitHub], pr: int, repo: Path, *, before: str) -> None:
    """After a plan run that did not finish, say what a plan it left half written misses."""
    if not run_git(repo, "diff", "--name-only", before, "--", PLANS_FOLDER):
        return
    specs = [path for path in context.github.changed_files(pr) if SPEC_FILE.match(path)]
    missing = missing_parts(repo, specs)
    if missing:
        refuse_plan(context, pr, missing, [])


def refuse_plan(
    context: PrContext[GitHub], pr: int, missing: list[str], problems: list[str]
) -> Outcome:
    """Say on the PR what stops the plan. Missing parts also stop every approval of it."""
    blocks: list[str] = []
    if missing:
        blocks.append(
            f"The plan does not count: {'; '.join(missing)}. Comment `{REVISE_PLAN.word}` to "
            "have it completed."
        )
    if problems:
        listed = "\n".join(f"- {p}" for p in problems)
        blocks.append(f"The plan is not ready for review:\n\n{listed}")
    message = "\n\n".join(blocks)
    mark = f"\n<!-- harness-{INCOMPLETE_KIND} v1 project={context.project.id} -->"
    context.github.create_comment(pr, message + (mark if missing else ""))
    outcome = Outcome(code=1)
    outcome.warn(message)
    return outcome


def missing_parts(repo: Path, specs: list[str]) -> list[str]:
    """What the plans of these specs lack in their opening."""
    found = [SPEC_FILE.match(spec) for spec in specs]
    plans = [p for f in found if f for p in sorted((repo / PLANS_FOLDER).glob(f"{f[1]}-*.md"))[:1]]
    texts = [(repo / spec).read_text(encoding="utf-8") for spec in specs if (repo / spec).is_file()]
    small = not review_needed([*texts])
    problems = [p for plan in plans for p in plan_problems(plan.read_text("utf-8"), small=small)]
    return list(dict.fromkeys(problems))
