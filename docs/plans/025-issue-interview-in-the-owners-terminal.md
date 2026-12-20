# Plan 025: The issue interview runs in the owner's terminal, technical design

Technical plan for `specs/025-issue-interview-in-the-owners-terminal.md` (issue #94). The spec says
what and why; this plan says how. Tests are tagged `spec025_ACn`. No new dependency and no new
decision record. The interview on GitHub is spec 026 and its own plan.

Drafted together with the spec at the owner's request (2026-12-18), ahead of the AC approval. It is
checked again once the ACs are approved, and changed if they change.

This plan is a change record. The current design lives in `docs/system/`.

## Cause

`skills/issue/SKILL.md` step 1 runs `harness-rules show product-owner --step`, which fails unless
`HARNESS_ROLE` is set, so the skill stops in the owner's own session. `harness-step` sets the role,
but takes `<step> <pr>` with a number (`cli/step.py`) and runs `claude -p` with stream-json output
(`adapters/claude_cli.py`, `claude_command`), which never reads the owner's answers.

## Contract

`harness-step issue [--short] "<rough line>"`: the issue step alone takes a line instead of a
number.

1. Check first, all at once (AC7 to AC9): a non-empty line; standard input and output are a
   terminal (`sys.stdin.isatty()` and `sys.stdout.isatty()`) and `GITHUB_ACTIONS` is not set; the
   project's settings load; the team's GitHub access can be made. Every problem is printed together,
   with exit code 2, before Claude Code starts. The no-terminal message names the interview label
   on GitHub as the other way (AC8).
2. Start Claude Code interactively: `claude "/vidhi:issue [--short] <line>" --model <model>` (no
   `-p`, no stream-json), with the same minimal environment `run_step` builds: `HARNESS_ROLE` set
   to `product-owner`, the team's short-lived GitHub access, the model from `Project.model_for`.
   Standard input and output are the owner's terminal. The plugin's hooks run as in every step, so
   the guard applies.
3. The skill creates the issue only after the owner's yes, as today (step 10), and prints its link.
4. No run record is posted: there is no PR or issue before the interview, and an interactive run
   reports no usage.
   Whether the harness can keep the session's transcript, as it does for headless steps, is
   checked during the tests step; it is not a criterion.

## Changes

- `src/vidhi/core/steps.py`: `LINE_STEPS = {"issue"}`, the steps that take a line, with a comment
  saying why.
- `src/vidhi/cli/step.py`: parse `issue` with a line; other steps keep `<step> <pr>`.
- `src/vidhi/services/run_step.py`: `run_interactive_step(step, line, short, context, run)`,
  sharing the environment and model code with `run_step` (extract `_step_env` if needed); no gates,
  no run record.
- `src/vidhi/adapters/claude_cli.py`: `claude_interactive_command(prompt, *, model, plugin_dir)`
  and a runner that inherits the terminal.
- `skills/issue/SKILL.md`: usage line says to start it with `harness-step issue "<line>"` (or the
  `vidhi` shell function from the setup guide).
- `skills/run/SKILL.md` and `docs/setup-guide.md`: how to start from a rough line.
- `docs/product/intake-and-spec.md`: SPEC-48 to SPEC-50 planned (this PR); marked built with the
  code.

## Checks

- C1 (AC1, AC3): the built command has no `-p`, carries the line and the model, and the
  environment has `HARNESS_ROLE=product-owner` and no owner sign-in.
- C2 (AC7, AC8, AC9): an empty line, no terminal, `GITHUB_ACTIONS=true` and a broken settings file
  together print four problems, name the interview label, and start nothing.
- C3 (AC10): `harness-step review 12` builds the same command as today.
- C4 (AC2, AC4, AC5, AC6): covered by the skill text tests (questions one at a time, create only on
  yes, `--short`), and by one manual run on the owner's computer, recorded on the PR.

Tests go in `tests/test_cli.py` and a new `tests/test_interactive_step.py`, written first and
shown failing.

## Risks

- An interactive session can run longer and cost more than a headless step. The owner can stop at
  any time (AC5); a turn cap does not apply to an interactive session.
- Windows terminals: checked by the owner's manual run (C4), since CI has no interactive terminal.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.

## Changes while building

- New modules instead of growing old ones: `run_step.py` and `claude_cli.py` are at the 300-line
  limit. The interactive command and runner are in `vidhi.adapters.claude_interactive`, the step in
  `vidhi.services.interactive_step`, and the environment code both steps share (two empty folders,
  the minimal environment, the model for subagents) moved out of `run_step` into
  `vidhi.services.team_env`, so the two cannot drift.
- `run_interactive_step(step, line, *, short, run)`: the project folder and the owner's
  environment are carried by `InteractiveRun`, with the runner and the terminal flag, to keep the
  argument list short.
- A GitHub workflow and a missing terminal are reported as two problems when both hold, so the
  all-at-once check names four problems in C2, as planned.
- The words after `issue` (and after `--short`) are joined with spaces, so the line works with or
  without quotes.
- Transcript (plan "Contract" item 4): the harness keeps none for this step. Claude Code keeps its
  own session transcript in the owner's Claude folder, as for any interactive session.
- The no-terminal message names the `interview` label on GitHub (AC8). That label works once
  spec 026 is built.
- `skills/run/SKILL.md` tells the owner to start the interview in a terminal instead of starting it
  itself, because the owner's own session cannot hand its terminal to a second Claude Code.
- C4, the manual run on the owner's computer (Windows included), is still to do and is recorded on
  the PR.
