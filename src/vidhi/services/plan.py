"""What harness-step does around the plan gate: check the plan the engineer wrote, answer an early
approval and record which plan was approved."""

from pathlib import Path

from vidhi.adapters.git import commit_id, run_git
from vidhi.core.ac_coverage import SPEC_FILE
from vidhi.core.commands import APPROVE_PLAN, REVISE_PLAN, is_command
from vidhi.core.context import PrContext
from vidhi.core.early_approval import early_approval
from vidhi.core.github import Comment, GitHub
from vidhi.core.ledger import Finding, LedgerError
from vidhi.core.markers import read_markers
from vidhi.core.outcome import Outcome
from vidhi.core.part_findings import held
from vidhi.core.plan_gate import (
    PLAN_STEP,
    Revisions,
    acs_without_test,
    pin_text,
    promise_problems,
    review_needed,
    revision_requests,
)
from vidhi.core.plan_standing import PlanStanding, plan_standing
from vidhi.core.reviewed import work_began_at
from vidhi.core.run_record import read_run_records
from vidhi.core.step_approval import first_finished
from vidhi.core.steps import PLAN_CHALLENGE
from vidhi.core.team_message import working, your_turn
from vidhi.services.design_comments import unanswered_approvals
from vidhi.services.owner_commands import load_ledger
from vidhi.services.part_plan import files_opened_for_the_spec, part_problems
from vidhi.services.plan_files import plan_paths, same_as_now
from vidhi.services.plan_refusal import PLANS_FOLDER, missing_for, plan_of, refuse_plan
from vidhi.services.plan_work import revision_reply
from vidhi.services.risks import accept_listed, before_approval, risk_problems
from vidhi.services.self_check import plan_check_gaps
from vidhi.services.team_post import post_team

REOPENS = (
    f"Your `{REVISE_PLAN.word}` reopens the approved plan. The engineer revises it. If the text "
    "changes, the lead engineer reads it again, you approve again, and any tests already pushed "
    "are brought in line with it. If the plan and the criteria stay the same, your approval stands."
)


def plan_review_needed(github: GitHub, pr: int) -> bool:
    """Whether the specs on the PR, as they are now, ask the owner to approve the plan."""
    head = github.pull_request(pr).head_sha
    specs = [path for path in github.changed_files(pr) if SPEC_FILE.match(path)]
    return review_needed([github.file_text(path, head) for path in specs])


def current_standing(
    context: PrContext[GitHub], *, pr: int, comments: list[Comment]
) -> PlanStanding:
    """Where the plan stands after these comments, with the PR's findings as they are now."""
    return plan_standing(
        comments,
        load_ledger(context.github, context.project, pr).findings,
        head=context.github.pull_request(pr).head_sha,
        project=context.project.id,
        trusted=context.trusted,
        approvers=context.approvers,
        same=same_as_now(context, pr),
    )


def reply_to_early_approvals(
    context: PrContext[GitHub], *, pr: int, comments: list[Comment]
) -> set[int]:
    """Answer, once, each approval written before the lead engineer read the plan or while a plan
    finding was open. Returns the ids of the comments answered here."""
    waiting = unanswered_approvals(context, comments=comments, command=APPROVE_PLAN)
    if not waiting:
        return set()
    reviewed = plan_review_needed(context.github, pr)
    now = current_standing(context, pr=pr, comments=comments)
    answered: set[int] = set()
    for comment in waiting:
        # An approval the harness accepted is never taken back.
        if comment.id in now.accepted:
            continue
        up_to_it = [c for c in comments if c.id <= comment.id]
        then = current_standing(context, pr=pr, comments=up_to_it)
        # A plan with parts missing is refused also when nobody has to approve it.
        reason = early_approval(comment, then, now) if reviewed else then.incomplete
        if reason:
            marker = _answered_marker(context.project.id, comment)
            post_team(context.github, pr, your_turn(f"{reason}\n{marker}"))
            answered.add(comment.id)
    return answered


def reply_to_empty_plan_approvals(
    context: PrContext[GitHub], *, pr: int, comments: list[Comment]
) -> None:
    """Answer each approver's /approve-plan written before any plan was, once."""
    waiting = unanswered_approvals(context, comments=comments, command=APPROVE_PLAN)
    project = context.project.id
    first = first_finished(comments, step=PLAN_STEP, project=project, trusted=context.trusted)
    for comment in waiting:
        up_to_it = [c for c in comments if c.id <= comment.id]
        # An approval of an unfinished plan is answered with what the plan misses.
        if current_standing(context, pr=pr, comments=up_to_it).incomplete:
            continue
        if first is None or comment.id < first:
            text = (
                f"`{APPROVE_PLAN.word}` from {comment.author} counts for nothing: no plan had "
                f"been written when it was posted.\n"
                f"<!-- harness-command v1 project={project} comment={comment.id} -->"
            )
            post_team(context.github, pr, your_turn(text))


def waiting_revisions(context: PrContext[GitHub], comments: list[Comment]) -> Revisions:
    """The /revise-plan comments on the PR that are not answered yet."""
    return revision_requests(
        comments,
        project=context.project.id,
        trusted=context.trusted,
        approvers=context.approvers,
    )


def reply_to_refused_revisions(
    context: PrContext[GitHub], *, pr: int, comments: list[Comment]
) -> Revisions:
    """Answer each request that starts nothing, once, and return all the unanswered ones."""
    revisions = waiting_revisions(context, comments)
    for comment, reply in revisions.refused:
        marker = _answered_marker(context.project.id, comment)
        post_team(context.github, pr, your_turn(f"{reply}\n{marker}"))
    return revisions


def refused_plan_comment(context: PrContext[GitHub], pr: int, comment: Comment) -> bool:
    """Reply to a plan approval or a request to revise that does not count. True when it starts
    nothing."""
    comments = context.github.comments(pr)
    if is_command(comment.body, REVISE_PLAN.word):
        revisions = reply_to_refused_revisions(context, pr=pr, comments=comments)
        if comment.id not in {waiting.id for waiting in revisions.waiting}:
            return True
        announce_reopening(context, pr=pr)
        return False
    if is_command(comment.body, APPROVE_PLAN.word):
        try:
            comments = before_approval(context, pr=pr)
            pin_approved_plan(context, pr=pr, comments=comments)
            comments = context.github.comments(pr)
            early = reply_to_early_approvals(context, pr=pr, comments=comments)
        except LedgerError:
            # The next run says on the PR what is wrong with the findings record.
            return False
        # Open findings need an answer or a ruling, so nothing starts. A plan nobody has read yet
        # does carry on, with its challenge.
        if comment.id not in early:
            return False
        standing = current_standing(context, pr=pr, comments=comments)
        return standing.challenged or bool(standing.incomplete)
    return False


def mark_revisions_answered(
    context: PrContext[GitHub], *, pr: int, waiting: tuple[Comment, ...]
) -> None:
    """Record that the plan run which just finished answered these requests."""
    if not waiting:
        return
    markers = "\n".join(_answered_marker(context.project.id, comment) for comment in waiting)
    text = f"{revision_reply(context, pr, waiting, REVISE_PLAN.word)}\n{markers}"
    post_team(context.github, pr, working(text))


def _answered_marker(project: str, comment: Comment) -> str:
    """The hidden line that says a command was answered."""
    return f"<!-- harness-command v1 project={project} comment={comment.id} -->"


def pin_approved_plan(context: PrContext[GitHub], *, pr: int, comments: list[Comment]) -> None:
    """Save on the PR which plan was approved and at which commit, once."""
    if not any(is_command(c.body, APPROVE_PLAN.word) for c in comments):
        return
    state = current_standing(context, pr=pr, comments=comments)
    if state.record or not state.approved or state.version is None or state.approval is None:
        return
    accepted = accept_listed(context, pr, comments, approval=state.approval.id)
    head = context.github.pull_request(pr).head_sha
    paths = sorted(plan_paths(context.github, pr, head))
    text = pin_text(
        context.project,
        pr=pr,
        plan=state.version,
        approval=state.approval,
        head=head,
        paths=paths,
    )
    if accepted:
        text += f"\n\nAccepted as risks: {', '.join(accepted)}."
    context.github.create_comment(pr, text)


def announce_reopening(context: PrContext[GitHub], *, pr: int) -> None:
    """Say once, for each request to revise an approved plan, what will be done again."""
    comments = context.github.comments(pr)
    waiting = waiting_revisions(context, comments).waiting
    if not waiting or not current_standing(context, pr=pr, comments=comments).accepted:
        return
    project = context.project.id
    said = {
        int(marker.fields["comment"])
        for comment in comments
        if comment.author in context.trusted
        for marker in read_markers(comment.body, kind="reopen", project=project)
    }
    for request in waiting:
        if request.id not in said:
            marker = f"<!-- harness-reopen v1 project={project} comment={request.id} -->"
            post_team(context.github, pr, working(f"{REOPENS}\n{marker}"))


def check_plan(context: PrContext[GitHub], pr: int, repo: Path, *, before: str) -> Outcome:
    """Check the plan step's changes, its test list and its answer to every plan finding."""
    github = context.github
    changed = run_git(repo, "diff", "--name-only", "-z", before).split("\0")
    allowed = (PLANS_FOLDER, *files_opened_for_the_spec(context, pr))
    problems = [
        f"The plan step may only change plans, but it changed {path}."
        for path in changed
        if path and not path.startswith(allowed)
    ]
    specs = [path for path in github.changed_files(pr) if SPEC_FILE.match(path)]
    for spec in specs:
        problems += _test_list_problems(repo, spec)
    findings = load_ledger(github, context.project, pr).findings
    for spec in specs:
        problems += risk_problems(repo, spec, findings)
    revised = [path for path in changed if path] + _revised_by_unfinished_run(context, pr, repo)
    problems += _answer_problems(findings, revised=bool(revised))
    problems += part_problems(context, pr, repo, findings, [*changed, *revised])
    if revised:
        standing = current_standing(context, pr=pr, comments=github.comments(pr))
        gaps = plan_check_gaps(context, pr, findings=findings, standing=standing)
        problems += [gaps] if gaps else []
    # A plan nobody touched keeps the shape it was approved in.
    missing = missing_for(context, pr, repo, revised, before=before)
    if not problems and not missing:
        return Outcome()
    return refuse_plan(context, pr, missing, problems)


def _revised_by_unfinished_run(context: PrContext[GitHub], pr: int, repo: Path) -> list[str]:
    """The plan files changed by the plan runs right before this one, which did not finish."""
    records = read_run_records(
        context.github.comments(pr), project=context.project.id, trusted=context.trusted
    )
    runs = [r for r in records if r.fields["step"] == PLAN_STEP]
    if not runs or runs[-1].fields["outcome"] == "ok":
        return []
    try:
        began = commit_id(repo, work_began_at(runs, PLAN_STEP) or "")
    except ValueError:
        # The commit is gone, for example after a force push.
        return []
    folders = (PLANS_FOLDER, *files_opened_for_the_spec(context, pr))
    return run_git(repo, "diff", "--name-only", began, "--", *folders).split()


def _answer_problems(findings: tuple[Finding, ...], *, revised: bool) -> list[str]:
    """The plan findings the engineer left without an answer, or accepted without a change."""
    aside = held(findings)
    ours = [f for f in findings if f.step == PLAN_CHALLENGE and f.id not in aside]
    problems = [
        f"{f.id} has no answer: revise the plan, or reject it with evidence."
        for f in ours
        if f.status == "open"
    ]
    if not revised:
        problems += [
            f"{f.id} was {f.status}, but the plan did not change."
            for f in ours
            if f.status in ("accepted", "upheld")
        ]
    return problems


def _test_list_problems(repo: Path, spec: str) -> list[str]:
    """What is wrong with the test list of this spec's plan."""
    path = plan_of(repo, spec)
    if path is None or not (repo / spec).is_file():
        return [f"There is no plan for {spec} in {PLANS_FOLDER}."]
    plan = path.read_text(encoding="utf-8")
    problems = promise_problems(plan)
    missing = acs_without_test((repo / spec).read_text(encoding="utf-8"), plan)
    if missing:
        names = ", ".join(f"AC{n}" for n in missing)
        problems.append(f"{path.name} has no planned test: {names}.")
    return problems
