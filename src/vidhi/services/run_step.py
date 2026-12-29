"""Runs one team step as its role and posts a record of the run."""

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Any, cast

from vidhi.adapters.claude_cli import (
    Claude,
    claude_command,
    result_message,
    secret_values,
)
from vidhi.adapters.transcripts import provider_of
from vidhi.config.env import environment
from vidhi.config.wiring import with_agent_token
from vidhi.core.claude_sign_in import Kind, SignIn
from vidhi.core.context import PrContext
from vidhi.core.github import Comment, GitHub
from vidhi.core.outcome import Outcome
from vidhi.core.project import Project
from vidhi.core.run_output import last_words, shown_last_words
from vidhi.core.run_record import (
    TIME_FORMAT,
    RunDetails,
    Usage,
    format_record,
    harness_hash,
    outcome_of,
    read_run_records,
    seconds_between,
    step_rules_hash,
)
from vidhi.core.steps import FREEZE_STEPS, ISSUE_STEPS, PAGE_STATUS, STEP_ROLES
from vidhi.services import guard_sign
from vidhi.services.around_step import (
    Before,
    answer_after,
    check_after,
    look_before,
    pass_gates,
)
from vidhi.services.box_run import kept
from vidhi.services.claude_run import ClaudeRun, explain_refused_model, keep_transcript
from vidhi.services.claude_run import RunPlace as RunPlace
from vidhi.services.fix_loop import fix_instructions, note_fix_used
from vidhi.services.gates import GateInput, open_blocking_tests
from vidhi.services.owner_commands import apply_owner_commands
from vidhi.services.page_status import run_page_status
from vidhi.services.plugin_record import post_record_without_plugin
from vidhi.services.prepared_run import prepared_run
from vidhi.services.sign_in import run_sign_in
from vidhi.services.step_result import Ended
from vidhi.services.test_settings import setup_problem
from vidhi.services.ticket_totals import post_run_record


def _prompt(
    step: str,
    pr: int,
    context: PrContext[GitHub],
    arguments: tuple[str, ...],
    comments: list[Comment],
) -> str:
    """The step's skill with its arguments. A fix round also gets what the owner wrote with /fix."""
    said = fix_instructions(context, comments) if step == "fix" else ()
    return " ".join((f"/vidhi:{step} {pr}", *arguments, *said))


def run_step(
    step: str, pr: int, context: PrContext[GitHub], run: ClaudeRun[Claude], *, commands: bool = True
) -> Outcome:
    """Check the gates, run Claude for one step and post the run record."""
    project, github = context.project, context.github
    claude, plugin_dir, place = run.claude, run.plugin_dir, run.place
    outcome = Outcome()
    # Settled before anything is read or changed.
    signed = run.sign_in or run_sign_in(environment())
    cannot_start = _start_refusal(step, signed, project)
    if cannot_start:
        return _stop(outcome, *cannot_start)
    role = STEP_ROLES[step]
    comments = github.comments(pr)
    earlier = read_run_records(comments, project=project.id, trusted=context.trusted)
    round_number = 1 + sum(1 for record in earlier if record.fields["step"] == step)
    head = "" if step in ISSUE_STEPS else github.pull_request(pr).head_sha
    # On a PR, the owner's `block R3` and ruling comments first, so the gates below see the findings
    # they changed. A ledger that cannot be read or saved stops the step.
    if commands and step not in ISSUE_STEPS and not _apply_commands(context, pr, outcome):
        return outcome
    gate = GateInput(step, context, pr, comments, round_number, head)
    refusal = pass_gates(gate)
    if refusal:
        return _stop(outcome, 1, refusal)
    if step == PAGE_STATUS:
        return run_page_status(context, pr, outcome, round_number=round_number)

    # Plugin skills are namespaced by the plugin's name, so the step's skill is /vidhi:<step>.
    prompt = _prompt(step, pr, context, run.arguments, comments)
    model = project.model_for(step)
    command = claude_command(
        prompt, model=model.name, max_turns=project.caps.get(step), plugin_dir=plugin_dir
    )
    source = with_agent_token(dict(environment()), project)
    with prepared_run(
        project,
        source,
        step=step,
        model=model.name,
        plugin_dir=plugin_dir,
        signed=signed,
        box=run.box,
    ) as ready:
        if ready.problem:
            post_record_without_plugin(
                context,
                pr,
                step,
                round_number,
                place.ran_by,
                signed.kind,
                outcome,
                **({"note": ready.note} if ready.note else {}),
            )
            return _stop(outcome, 1, ready.problem)
        env = ready.env
        before = look_before(gate, run.repo, env)
        if before.merge and before.merge.refusal:
            return _stop(outcome, 1, before.merge.refusal)
        started = utc_now()
        undo = partial(check_after, gate, run.repo, before, Ended(finished=False))
        failed: list[str] = []
        ask = partial(kept, partial(claude, command, env), failed)
        output = _ask(ask, undo if before.merge else None)
        ended = utc_now()
        guarded = ready.guard_called()
    known = secret_values(env)
    outcome.last_message = shown_last_words(last_words(output), known=known)
    # The file name says which run it is; no ":" in the time, which Windows does not allow.
    transcript = keep_transcript(
        place,
        f"{project.id}-pr{pr}-{step}-r{round_number}-{started.replace(':', '')}.jsonl",
        output,
        known,
    )
    result = result_message(output)
    if result is None:
        return _no_result(gate, run.repo, before, failed, (place.ran_by, signed.kind), outcome)

    claude_ended = _claude_ended(outcome, result, guarded=guarded, failed=failed)
    models = tuple(cast(dict[str, Any], result.get("modelUsage") or {}))
    details = RunDetails(
        provider=provider_of(models),
        models=models,
        command=tuple(command),
        prompt=prompt,
        started=started,
        ended=ended,
        transcript=transcript,
        ran_on=place.ran_on,
        run_url=place.run_url,
        model=model.name,
        model_from=model.source,
        refused=run.box.refused if run.box else (),
    )
    checked = check_after(gate, run.repo, before, Ended(claude_ended == "ok", outcome.last_message))
    # Work that fails its checks is not done yet, so the run is not ok.
    ended_as = "error" if checked and checked.code else claude_ended
    record = format_record(
        project,
        role=role,
        step=step,
        round_number=round_number,
        harness=harness_hash(project, step=step, generic_dir=run.generic_dir),
        rules=step_rules_hash(project, role=role, generic_dir=run.generic_dir),
        head=head,
        usage=replace(Usage.from_result(result), duration_s=seconds_between(started, ended)),
        outcome=ended_as,
        freeze=head if ended_as == "ok" and _freezes_tests(gate) else None,
        details=details,
        ran_by=place.ran_by,
        sign_in=signed.kind,
    )
    post_run_record(context, pr, record, outcome)
    if claude_ended == "ok":
        return _finished(outcome, gate, checked)
    outcome.warn(f"Step '{step}' did not finish (outcome: {claude_ended}).")
    explain_refused_model(outcome, result, model)
    return _stop(outcome, 1, outcome.last_message)


def _start_refusal(step: str, signed: SignIn, project: Project) -> tuple[int, str] | None:
    """The exit code and reason when the step cannot start at all, or None."""
    if step not in STEP_ROLES:
        return 2, f"Unknown step '{step}'. Steps: {', '.join(sorted(STEP_ROLES))}"
    # Updating a page's status calls no Claude, so it needs no sign-in.
    if signed.problem and step != PAGE_STATUS:
        return 1, signed.problem
    cannot_test = setup_problem(step, project)
    return (1, cannot_test) if cannot_test else None


def _apply_commands(context: PrContext[GitHub], pr: int, outcome: Outcome) -> bool:
    """Apply the owner's comments on the PR, and say whether the step may go on."""
    applied = apply_owner_commands(context, pr=pr)
    outcome.include(applied)
    if applied.code:
        outcome.code = 1
    return not applied.code


def _ask[Said](ask: Callable[[], Said], undo: Callable[[], object] | None) -> Said:
    """Run Claude. When it is cut off, a merge the step started is undone first."""
    try:
        return ask()
    except BaseException:
        if undo:
            undo()
        raise


def _no_result(  # noqa: PLR0913, PLR0917 (the facts of a run that left nothing to count)
    gate: GateInput,
    repo: Path | None,
    before: Before,
    failed: list[str],
    billed: tuple[str, Kind | None],
    outcome: Outcome,
) -> Outcome:
    """Close a run that left no result to count. One the container stopped still gets a record."""
    check_after(gate, repo, before, Ended(finished=False))
    if not failed:
        outcome.warn("Claude produced no result message; no run record posted.")
        return _stop(outcome, 1, outcome.last_message)
    post_record_without_plugin(
        gate.context,
        gate.pr,
        gate.step,
        gate.round_number,
        *billed,
        outcome,
        note="The container stopped the step, so there is no usage to count.",
    )
    return _stop(outcome, 1, failed[0])


def _claude_ended(
    outcome: Outcome, result: dict[str, Any], *, guarded: bool, failed: list[str]
) -> str:
    """How the run ended. One in which the guard was never called failed, and the message says so
    before anything else. So did one whose container failed."""
    for why in failed:
        outcome.warn(why)
    if failed:
        return "error"
    if guarded:
        return outcome_of(result)
    outcome.warn(guard_sign.NOT_STARTED)
    outcome.last_message = f"{guard_sign.NOT_STARTED}\n\n{outcome.last_message}".strip()
    return "error"


def _freezes_tests(gate: GateInput) -> bool:
    """Whether a clean run of this step freezes the tests: none has an open blocking finding."""
    context = gate.context
    return gate.step in FREEZE_STEPS and not open_blocking_tests(
        context.github, context.project, gate.pr
    )


def _finished(outcome: Outcome, gate: GateInput, checked: Outcome | None) -> Outcome:
    """Close a run that finished: mark the requests it answered and add the result of its checks."""
    answer_after(gate, checked)
    if checked:
        outcome.include(checked)
        outcome.code = checked.code
    if gate.step == "fix" and not outcome.code:
        note_fix_used(gate.context, gate.pr, gate.comments)
    return outcome


def _stop(outcome: Outcome, code: int, message: str) -> Outcome:
    """End the step here: add the message as an error line and set the exit code."""
    outcome.warn(message)
    outcome.code = code
    return outcome


def utc_now() -> str:
    """The time now in UTC, to the second, as 2026-12-07T13:20:00Z."""
    return datetime.now(UTC).strftime(TIME_FORMAT)
