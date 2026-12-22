# Plan 036: An existing project is checked against what is written, technical design

Technical plan for `specs/036-describe-an-existing-project.md` (issue #96). Tests are tagged
`spec036_ACn`. No new dependency and no new decision record: the step is the issue interview's
pattern (plan 025) with another skill.

This plan is a change record. The current design lives in `docs/system/`.

## Contract

`harness-step onboard [area words]`: opens Claude Code in the owner's terminal as `/vidhi:onboard
[area]`, as the product owner, in the same locked-down environment as the issue interview. The
words after `onboard` are the area, joined with spaces. With no words, the skill proposes areas.

The skill (`skills/onboard/SKILL.md`) runs the step in this order:

1. Pick the area (AC1). With none named, the engineer helper lists the project's areas and the
   owner picks one.
2. Show the commands the engineer wants to run, and run only those the owner agrees to (AC2).
3. Start two helpers together: the engineer (`vidhi:engineer`), who reads and runs the code, and
   the product owner (`vidhi:product-owner`), who reads `specs/` and `docs/product/`. Each gets
   only the area, never the other's report (AC4). The engineer marks each behaviour as seen by
   running or only read, with the reason when it could not be run (AC3).
4. Compare the two reports into the gap report, each gap one of three kinds (AC5).
5. Interview the owner: one gap or one group of like gaps at a time, each with a recommended
   answer. The owner says code right, bug or open (AC6, AC7).
6. Write product pages only, in one PR that holds the gap report (AC10). A bug gap is written as
   not yet working, with a bug issue created on the owner's yes (AC8). An open gap, or one not
   reached, is listed in the PR and written on no page (AC9). A later run reads the earlier PRs
   and the pages and asks only about gaps that are new or open (AC11).

## Changes

- `core/steps.py`: `onboard` in `STEP_ROLES` (product-owner) and `ISSUE_STEPS`; `LINE_STEPS` gains
  it; `OPTIONAL_LINE_STEPS = {"onboard"}` names the steps whose line may be empty.
- `services/interactive_step.py`: an empty line is a problem only for a step that needs one; the
  "no terminal" and "GitHub workflow" messages name the label that starts the same step on
  GitHub, `interview` for the issue step and `onboarding` for this one. No run record is posted
  for `onboard`: it creates no issue of its own to record on.
- `skills/onboard/SKILL.md`: the step above.
- `services/existing_code.py`: `has_existing_code(folder)`, true when a tracked file has a source
  extension. `cli/setup.py` prints one line naming `harness-step onboard` after the files are
  written, and runs nothing (AC12).
- `skills/run/SKILL.md`, `docs/setup-guide.md`, `docs/product/adoption.md`: the step is named.

## Checks

- C1 (AC1): the command carries `/vidhi:onboard` and the area words; with no words it still
  starts.
- C2 (AC2, AC3, AC4, AC5, AC6, AC7, AC8, AC9, AC10, AC11): the skill text names each rule. A real
  run is the owner's manual run on his computer, recorded on the PR.
- C3 (AC12): setup on a folder with source files names the step and runs no Claude; on a folder
  with none it names nothing.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.
