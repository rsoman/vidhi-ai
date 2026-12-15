"""The gates a step must pass before Claude runs: what each step waits for, and why.

Why apart from run_step: the gates are the rules the owner cares most about (who may approve, what
blocks the next step), so they sit in one short module that reads as a list of rules, and the step
runner only asks whether a refusal came back.
"""

from vidhi.core.github import Comment, GitHub
from vidhi.core.ledger import Ledger
from vidhi.core.owner import is_approver_comment, not_approver_reason
from vidhi.core.project import Project
from vidhi.services.owner_commands import load_ledger


# Exempt from the argument limit: until the run context object lands, the GitHub client,
# project and comments travel separately; approvers are named at every call.
def gate_refusal(  # noqa: PLR0913
    step: str,
    github: GitHub,
    project: Project,
    pr: int,
    comments: list[Comment],
    *,
    approvers: frozenset[str],
) -> str | None:
    """Why the step may not start yet, or None if it may (spec 002 AC8, AC12, AC24).

    Why here: harness-step checks before Claude runs, so no agent can skip a gate, and the same
    check holds on the owner's machine and in Actions.

    How:
    1. tests: needs an approver's /approve-spec. With no approver named, refuse and name the
       variable to set (spec 001 AC14). Otherwise look for comments whose first line is exactly
       /approve-spec; one an approver wrote themselves passes (vidhi.core.owner: their login and no
       Claude footer). Every other approval, the agent App's or one Claude posted under an
       approver's login, is listed in the refusal as ignored with the reason, so the owner sees why
       (AC24, spec 001 AC13);
    2. implement: refused while the ledger has an open blocking test finding (T...), naming them
       (AC12);
    3. fix: refused while any finding is disputed, naming them, so the owner can rule in as
       many comments as they like and pay for one round (spec 006 AC15). The waiting rulings were
       applied just before this check (run_step);
    4. every other step has no gate here.
    """
    if step == "tests":
        if not approvers:
            return (
                f"No approver is named, so no gate can pass. Set {project.owner_variable} to the "
                "approvers' GitHub logins, separated by commas."
            )
        approvals = [c for c in comments if _is_command(c.body, "/approve-spec")]
        if not any(is_approver_comment(c, approvers) for c in approvals):
            ignored = "".join(
                f" (ignored /approve-spec from {c.author}: {not_approver_reason(c)})"
                for c in approvals
            )
            return f"Waiting for an approver's /approve-spec on PR {pr}.{ignored}"
    if step == "implement":
        open_ids = open_blocking_tests(github, project, pr)
        if open_ids:
            return f"Blocking test findings still open: {', '.join(open_ids)}. Triage them first."
    if step == "fix":
        disputed = load_ledger(github, project, pr).disputed_ids()
        if disputed:
            return (
                f"Disputes still open on PR {pr}: {', '.join(disputed)}. The fix round waits until "
                "an approver rules on each (/uphold <id> or /dismiss <id>), so every upheld "
                "finding is fixed in one round."
            )
    return None


def _is_command(body: str, command: str) -> bool:
    """Whether the comment's first line is exactly this command, spaces around it aside.

    Why the whole first line: "I will /approve-spec tomorrow" must not pass a gate, and a command
    followed by a note on later lines still counts.
    """
    lines = body.strip().splitlines()
    return bool(lines) and lines[0].strip() == command


def open_blocking_tests(github: GitHub, project: Project, pr: int) -> list[str]:
    """The ids of the ledger's open blocking test findings (T...), in ledger order.

    Why: any of them blocks the freeze point (spec 002 AC12) and the implement gate, which names
    them. Only this project's ledger comment counts; no ledger means none.
    """
    for _, body in github.list_comments(pr):
        ledger = Ledger.from_comment(body, project=project.id)
        if ledger is not None:
            return [
                f.id
                for f in ledger.findings
                if f.id.startswith("T")
                and f.blocking
                and f.status not in ("resolved", "dismissed", "deferred")
            ]
    return []
