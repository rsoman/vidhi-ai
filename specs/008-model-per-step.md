# 008: Choose the model per step

- **Status:** draft (awaiting the owner's approval of the ACs)
- **Owner:** Claude-generated
- **Phase:** v0.2.0 (milestone 1 on GitHub: everything before Vaikhari moves onto the harness)
- **Technical plan:** `docs/plans/008-model-per-step.md` (written after the ACs are approved)
- **Source:** issue #27, spec 001 AC4 and AC12, spec 002 AC43, ADR 0002.

## Goal

The owner chooses which Claude model each step of the team uses, for example the strongest model
for review and a cheaper one for implementing, so the strongest model is spent where judgement
matters most. A project that chooses nothing keeps one model for every step, as today.

## Who it is for

- **The owner**, who pays for every run out of shared subscription limits and wants the best
  result per unit of those limits.

## Out of scope

- Choosing a model per role, per PR or per run from the command line. Per step only (issue #27).
- Choosing the model provider (issue #8). A step's model is a Claude model name.
- Picking models automatically, or switching model when a limit is near.
- The model of the owner's own Claude Code sessions, which the harness does not set.

## Journeys

1. **Choose.** The owner adds the steps they want on a different model to the project's settings,
   for example review on the strongest model, and opens a PR. Every step not named keeps the
   project's model.
2. **Check.** The health check confirms every named step exists and every model is filled in, and
   names any that is wrong.
3. **Compare.** Each run's record says which model ran the step and whether it came from the step's
   own setting or the project's, so the owner can compare cost and findings per step and model in
   the metrics and the export.

## Assumptions

- Stronger models use the shared subscription limits faster. The guide says so next to the
  setting; the harness does not measure limits (ADR 0002 forces: the owner's time and the
  subscription are the constraints).
- Spec 002's decision "Sonnet on Pro for all" (owner, 2026-12-05) stays the default: this spec adds a
  choice, it does not change the default.

## Acceptance criteria

Sources: issue #27, spec 001 AC4 and AC12, spec 002 AC43. Questions for the owner are marked
**Owner decision** with the recommended answer written into the AC.

- **AC1** A project can name a model for any step of the team. That step then always runs on that
  model, wherever it runs: on the owner's computer or on GitHub. (issue #27)
- **AC2** A step the project does not name runs on the project's model. A project that names no step
  runs exactly as before this change. (issue #27, upgrade without action)
- **AC3** A step name the harness does not have, or a step with an empty model, is an invalid
  setting: the harness runs nothing and the message names the setting and lists the valid steps.
  The health check reports the same before any run. (issue #27, spec 001 AC4)
- **AC4** When Claude refuses a step's model, for example a name it does not know or a model the
  subscription does not include, the step fails before doing any work, and the message names the
  step, the model and the setting it came from. (edge case)
- **AC5** Each run's record names the model the step ran on, and whether it came from the step's own
  setting or the project's. (spec 002 AC43, issue #27: compare models per step)
- **AC6** A step with two roles, such as the bug step, runs both parts on the step's model.
  (edge case)
- **AC7** The per-step models are part of the project's harness settings, which no team member can
  change. (spec 001 AC12)
- **AC8** The setup guide and the project template show the setting, with an example, and say that
  stronger models use the shared subscription limits faster. (issue #27)
- **AC9** **Owner decision.** A project can also set the steps' models by role, for example every
  lead-engineer step on one model; a step's own setting wins over its role's. (alternative raised in
  drafting, recommended **no** for now: per step is what the issue asks for, and two levels make it
  harder to see which model a step uses)

## Decisions

- Issue #27: per step, like the existing turn caps per step, falling back to the project's model.
- Spec 002 Decisions: Sonnet on Pro for all (owner, 2026-12-05) stays the default.
- **Owner decision needed on AC9.** Recommended no (per step only). Say yes if you would rather set
  "all lead-engineer steps on Opus" in one line.
