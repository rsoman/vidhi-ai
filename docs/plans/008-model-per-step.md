# Plan 008: Choose the model per step, technical design

Technical plan for `specs/008-model-per-step.md` (issue #27). The spec says what and why; this plan
says how. Tests are tagged `spec008_ACn`. No new decision record: an optional settings table read
by the existing package, and two Claude Code environment variables, with no new library.

This plan is a change record. The current design lives in `docs/system/`.

## Contract

### The setting (AC1, AC2, AC3, AC7)

An optional `[models]` table in `.harness/project.toml`, the same shape as `[caps]`:

```toml
[models]
review = "opus"
review-tests = "opus"
```

- A key must be one of the team's steps (`core/steps.STEP_ROLES`). Any other key fails loading
  with `[models] <key> is not a step. Valid steps: <sorted list>.`
- A value must be a non-empty string. An empty or non-string value fails loading with
  `[models] <key> must name a model, or leave the step out to use [project] model. Valid steps:
  <sorted list>.`
- `[models]` that is not a table fails loading too.
- The model text is passed to Claude Code as it is: the harness does not keep a list of model
  names, because Claude Code's aliases and ids change between releases (AC4 covers a refused one).

`Project.model_for(step)` returns a `StepModel(name, source)`: the step's own entry with source
`step`, else `[project] model` with source `project`. A project with no `[models]` gets source
`project` for every step and the same command line as before (AC2).

Every command loads the settings first, so an invalid `[models]` stops `harness-step`,
`harness-review` and every other command before anything runs; `harness-doctor` reports the same
message (AC3). The settings live in `.harness/`, which is on the guard's floor for every role and
which the review on GitHub reads from the default branch, so no team member can change them (AC7).

### Where the model is used (AC1, AC6)

`run_step` asks `model_for(step)` and:

1. passes the name as `claude --model`;
2. sets `CLAUDE_CODE_SUBAGENT_MODEL=<name>` and `CLAUDE_CODE_SUBAGENT_MODEL_FORCE=1` in the run's
   environment (`claude_cli.step_model_env`), so every subagent the step starts, whatever its
   definition or Claude's own choice says, runs on the step's model. Claude Code documents both
   variables (model configuration and subagent pages; the force switch needs Claude Code 2.1.257
   or later). The plugin's agent files name no model, and a test keeps it that way;
3. hashes the step's model into the harness hash instead of the project's model, so metrics never
   compare runs of the same step on different models as one group. A project with no `[models]`
   keeps the same hash.

The review on GitHub goes through `run_step`, so it uses the same model (AC1).

### A refused model (AC4)

Claude Code does not refuse an unknown `--model` at start: the first request fails and the run
ends with an error result. `claude_cli.model_refused(result)` reads that result: it is an error,
no model was used (`modelUsage` empty), and its text matches one of the refusal messages Claude
Code documents ("There's an issue with the selected model", "not a recognized model", "Model not
found", "isn't recognized", "restricted by your organization's settings"), or an API
`not_found_error` that names the model. Then the step fails with code 1 and the message:

`Step '<step>' did not start: Claude refused the model '<name>' (from <setting> in
.harness/project.toml). Choose a model Claude Code knows and the subscription includes.`

where `<setting>` is `[models] <step>` or `[project] model`. The run record is still posted (outcome
`error`, models `none`), so the attempt shows in the metrics.

Known limit: a model the organization's `availableModels` setting blocks at start is replaced by
the default model with only a warning, so that run does start and is not caught here. The run
record's `models=` field then shows the model that really ran.

### The run record (AC5)

Two new marker fields after `models=`: `model=<name>` (percent-encoded, it comes from the settings)
and `model_from=step|project`. The export decodes `model` like the other encoded fields. Records
written before this change have neither field and still read.

### Docs and template (AC8)

`project-template/.harness/project.toml` gets an empty `[models]` table with a commented example
and the limits warning; `harness-init` copies it with the comments. `docs/setup-guide.md` gets a
short section. AC9 is not built (per step only).

## Changes

- `src/vidhi/core/project.py`: `models` field, `_models` reader, `StepModel`, `model_for`.
- `src/vidhi/adapters/claude_cli.py`: `step_model_env`, `model_refused`.
- `src/vidhi/services/run_step.py`: the step's model for the command, the environment, the hash,
  the run record and the refusal message.
- `src/vidhi/core/run_record.py`: `RunDetails.model`, `RunDetails.model_from`; `harness_hash` uses
  the step's model.
- `src/vidhi/services/export.py`: `model` decoded.
- `project-template/.harness/project.toml`, `docs/setup-guide.md`.
- Docs: `docs/product/safety.md` SAFE-18 to SAFE-22 built, spec 008 status, system pages,
  changelog.

## Checks

- C1 (AC2): the command line of a project without `[models]` is the same as for the same project
  with an empty `[models]` table, with the project's model.
- C2 (AC4): an error result that is not about the model (for example a sign-in error) gives no
  model message.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.
