"""One team step with its role, and its run record: the work behind `harness-step <step> <pr>`
(the command is vidhi.cli.step).

Runs `claude -p "/vidhi:<step> <pr>" --output-format json` with HARNESS_ROLE set for the step's
role, the step's model (its own, or the project's) and the step's turn cap, in a minimal
environment (see minimal_env), then posts one run record built from Claude's result message. If
there is no result message, nothing is posted and the command fails.
"""

import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from vidhi.adapters.claude_cli import (
    Claude,
    claude_command,
    minimal_env,
    model_refused,
    result_message,
    step_model_env,
)
from vidhi.adapters.transcripts import provider_of, save_transcript
from vidhi.config.env import environment, transcripts_folder
from vidhi.config.wiring import with_agent_token
from vidhi.core.context import PrContext
from vidhi.core.github import GitHub
from vidhi.core.outcome import Outcome
from vidhi.core.project import SETTINGS_FILE, Project, StepModel
from vidhi.core.run_record import (
    RunDetails,
    Usage,
    format_record,
    harness_hash,
    outcome_of,
    read_run_records,
    step_rules_hash,
)
from vidhi.core.steps import DESIGN_APPROVAL_STEPS, FREEZE_STEPS, ISSUE_STEPS, STEP_ROLES
from vidhi.services.ac_coverage import check_pr_files
from vidhi.services.design_comments import pin_approved_design, reply_to_empty_approvals
from vidhi.services.gates import GateInput, gate_refusal, open_blocking_tests
from vidhi.services.owner_commands import apply_owner_commands
from vidhi.services.red_check import red_check

# The run record's transcript pointer when a run on GitHub keeps none: the repository is public, and
# GitHub lets every signed-in user download a public repository's run files.
NOT_KEPT_PUBLIC = "not-kept:public-repository"


@dataclass(frozen=True)
class RunPlace:
    """Where a step runs, for its run record and its transcript.

    ran_on is "local" (the owner's computer, the default) or "github"; run_url links the
    Actions run. keep_transcript is False for a run on GitHub in a public repository: no
    transcript is written, and the record says why (NOT_KEPT_PUBLIC).
    """

    ran_on: str = "local"
    run_url: str = ""
    keep_transcript: bool = True


LOCAL = RunPlace()


@dataclass(frozen=True)
class ClaudeRun[C: Claude]:
    """How Claude is started for a step, and where.

    claude runs the command line and returns Claude's output (C: the review passes one that also
    remembers its last run). generic_dir is the harness's generic rules folder. repo is the
    checkout the step runs in; with it, a tests step is followed by the red check. plugin_dir
    loads the vidhi plugin from a folder (`--plugin-dir`), as on a GitHub runner where nothing is
    installed; None loads the installed plugin. place says where the run is, for the run record
    and the transcript.
    """

    claude: C
    generic_dir: Path | None = None
    repo: Path | None = None
    plugin_dir: Path | None = None
    place: RunPlace = LOCAL


def run_step(
    step: str, pr: int, context: PrContext[GitHub], run: ClaudeRun[Claude], *, commands: bool = True
) -> Outcome:
    """Run one step with its role and post its run record; the outcome carries the exit code.

    context holds the project, its GitHub client, the approvers (none means no gate passes) and
    the trusted accounts; run says how Claude starts (ClaudeRun). commands=False means the
    caller applied the owner's commands itself (the review on GitHub, which may undo this run's
    ledger changes), so one posted since then waits for the next step.

    How:
    1. find the step's role, and its round from the trusted run records already on the PR;
    2. on a PR, apply the owner's waiting `block R3`, `/uphold` and `/dismiss` commands
       (apply_owner_commands) unless the caller did, then check the gates (gate_refusal), the fix
       round cap among them: a step that may not start yet prints why and stops before Claude runs;
    3. run `claude -p "/vidhi:<step> <pr>"` in a minimal environment with HARNESS_ROLE set, the
       step's model (Project.model_for) for the step and every subagent it starts, and its cap;
    4. a clean test review with no open blocking test findings records the head as the freeze point;
    5. after a clean tests step, check in repo that every criterion has a tagged scenario, then run
       the red check (_check_new_tests); a gap or a bad red fails the step;
    6. post the run record, with the model and where it came from, as an error when those checks
       failed. No result message from Claude means nothing is posted and the run fails; a model
       Claude refused fails the step with a message naming the step, the model and its setting.
    """
    project, github = context.project, context.github
    claude, plugin_dir, place = run.claude, run.plugin_dir, run.place
    outcome = Outcome()
    role = STEP_ROLES.get(step)
    if role is None:
        return _stop(outcome, 2, f"Unknown step '{step}'. Steps: {', '.join(sorted(STEP_ROLES))}")
    comments = github.comments(pr)
    earlier = read_run_records(comments, project=project.id, trusted=context.trusted)
    round_number = 1 + sum(1 for record in earlier if record.fields["step"] == step)
    head = "" if step in ISSUE_STEPS else github.pull_request(pr).head_sha
    # On a PR, the owner's `block R3` and ruling comments first, so the gates below see the findings
    # they changed. A ledger that cannot be read or saved stops the step.
    if commands and step not in ISSUE_STEPS:
        applied = apply_owner_commands(context, pr=pr)
        outcome.include(applied)
        if applied.code:
            outcome.code = 1
            return outcome
    refusal = _pass_gates(GateInput(step, context, pr, comments, round_number))
    if refusal:
        return _stop(outcome, 1, refusal)

    # Plugin skills are namespaced by the plugin's name, so the step's skill is /vidhi:<step>.
    prompt = f"/vidhi:{step} {pr}"
    model = project.model_for(step)
    command = claude_command(
        prompt, model=model.name, max_turns=project.caps.get(step), plugin_dir=plugin_dir
    )
    # Two empty folders, removed after the run: the GitHub CLI's config, so the agent cannot use
    # a stored sign-in, and the run's own home (see minimal_env).
    with tempfile.TemporaryDirectory(prefix="vidhi-run-") as scratch:
        gh_config, home = Path(scratch) / "gh", Path(scratch) / "home"
        gh_config.mkdir()
        home.mkdir()
        env = minimal_env(
            with_agent_token(dict(environment()), project),
            role=role,
            gh_config=gh_config,
            keep=(project.owner_variable,),
            home=home,
        )
        env.update(step_model_env(model.name))
        started = _utc_now()
        output = claude(command, env)
        ended = _utc_now()
    known = tuple(env[name] for name in ("GH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN") if name in env)
    # The file name says which run it is; no ":" in the time, which Windows does not allow.
    name = f"{project.id}-pr{pr}-{step}-r{round_number}-{started.replace(':', '')}.jsonl"
    transcript = _keep_transcript(place, name, output, known)
    result = result_message(output)
    if result is None:
        return _stop(outcome, 1, "Claude produced no result message; no run record posted.")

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
    )
    freeze = None
    if step in FREEZE_STEPS and outcome_of(result) == "ok":
        # Any open blocking test finding keeps the tests unfrozen.
        freeze = None if open_blocking_tests(github, project, pr) else head
    checked = None
    if step == "tests" and outcome_of(result) == "ok" and run.repo is not None:
        checked = _check_new_tests(github, project, pr, run.repo)
    record = format_record(
        project,
        role=role,
        step=step,
        round_number=round_number,
        harness=harness_hash(project, step=step, generic_dir=run.generic_dir),
        rules=step_rules_hash(project, role=role, generic_dir=run.generic_dir),
        head=head,
        usage=Usage.from_result(result),
        # Tests that fail the mechanical checks are not written yet, so the run is not ok.
        outcome="error" if checked and checked.code else outcome_of(result),
        freeze=freeze,
        details=details,
    )
    github.create_comment(pr, record)
    if outcome_of(result) != "ok":
        outcome.code = 1
        _explain_refused_model(outcome, result, model)
    elif checked:
        outcome.include(checked)
        outcome.code = checked.code
    return outcome


def _pass_gates(gate: GateInput) -> str | None:
    """Check the step's gates, with what the design gate posts around them.

    How: for the design and tests steps, first answer an /approve-design that counted for nothing,
    so the answer arrives even when the step is refused. Then check the gates. A tests step that
    passed them pins the design that was approved.
    """
    if gate.step in DESIGN_APPROVAL_STEPS:
        reply_to_empty_approvals(gate.context, pr=gate.pr, comments=gate.comments)
    refusal = gate_refusal(gate)
    if refusal is None and gate.step == "tests":
        pin_approved_design(gate.context, pr=gate.pr, comments=gate.comments)
    return refusal


def _stop(outcome: Outcome, code: int, message: str) -> Outcome:
    """End the step here: add the message as an error line and set the exit code."""
    outcome.warn(message)
    outcome.code = code
    return outcome


def _explain_refused_model(outcome: Outcome, result: dict[str, Any], model: StepModel) -> None:
    """Add an error line naming the step, the model and its setting, when Claude refused the model.

    Why: Claude's own message names only the model; the owner also needs to know which line of
    the settings to change, and whether it was the step's own model or the project's.
    """
    if model_refused(result):
        outcome.warn(
            f"Step '{model.step}' did not start: Claude refused the model '{model.name}' (from "
            f"{model.setting} in {SETTINGS_FILE.as_posix()}). Choose a model Claude Code knows "
            "and the subscription includes."
        )


def _keep_transcript(place: RunPlace, name: str, output: str, known: tuple[str, ...]) -> str:
    """Save the run's masked transcript where the place allows, and return the record's pointer.

    Why here, before the result is read: a run that crashed still leaves its transcript.

    How:
    1. a place that keeps no transcript (a public repository on GitHub) writes nothing and returns
       NOT_KEPT_PUBLIC, so the record says so;
    2. otherwise save it (save_transcript masks it); on GitHub the workflow uploads the folder with
       the run, so the pointer says "artifact:<file>" instead of "local:<file>".
    """
    if not place.keep_transcript:
        return NOT_KEPT_PUBLIC
    pointer = save_transcript(transcripts_folder(), name, output, known=known)
    if place.ran_on == "github" and pointer.startswith("local:"):
        return "artifact:" + pointer.removeprefix("local:")
    return pointer


def _check_new_tests(github: GitHub, project: Project, pr: int, repo: Path) -> Outcome:
    """The two mechanical checks after a clean tests step: AC coverage, then the red check.

    Why this order: tests that miss a criterion are sent back before anyone spends time running
    them. A failed coverage check stops here, so the red check runs on the engineer's next round.

    How: the coverage list or the gaps are posted on the PR either way, so the owner sees the
    result; a gap returns the failure, and a pass goes on to the red check.
    """
    coverage = check_pr_files(repo, project, base=github.pull_request(pr).base_sha, head="HEAD")
    github.create_comment(pr, coverage.message)
    if not coverage.passed:
        return _stop(Outcome(), 1, coverage.message)
    return _red_check(github, project, pr, repo)


def _red_check(github: GitHub, project: Project, pr: int, repo: Path) -> Outcome:
    """Fail the step when a new test fails for the wrong reason, before anyone reviews the tests.

    How: run the red check from the PR's base commit to the checkout's HEAD; on problems, post
    them on the PR (so the engineer's next run and the owner see them), and return them as an
    error with code 1.
    """
    result = red_check(repo, project, base=github.pull_request(pr).base_sha)
    if result.passed:
        return Outcome()
    lines = "\n".join(f"- {problem}" for problem in result.problems)
    github.create_comment(pr, f"Red check failed. Fix these before `/review-tests`:\n\n{lines}")
    return _stop(Outcome(), 1, f"Red check failed:\n{lines}")


def _utc_now() -> str:
    """The time now in UTC, to the second, as 2026-12-07T13:20:00Z."""
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
