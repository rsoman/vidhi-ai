# 016: The coverage list flags criteria excluded since the spec was approved

- **Status:** draft (awaiting the owner's approval of the ACs)
- **Owner:** Claude-generated
- **Phase:** v0.2.0 (milestone 1 on GitHub: everything before Vaikhari moves onto the harness)
- **Technical plan:** `docs/plans/016-flag-excluded-criteria.md` (written after the ACs are approved)
- **Source:** issue #25, spec 007 AC9, the owner's question of 2026-12-16 on who decides that a
  criterion needs no scenario.

## Goal

A criterion can be left out of the scenario check when the spec says it is not testable by a
scenario (spec 007 AC9). The owner approves that when approving the spec. This spec makes sure a
criterion left out later, after the approval, cannot slip through unseen: the coverage list on the
PR shows it, so the owner can see it and decide.

## Who it is for

- **The owner**, who approves the spec and wants to know when a criterion is dropped from the
  scenario check afterwards.

## Out of scope

- Stopping the change. The flag tells the owner; it does not fail the check or block the PR. The
  owner answers by reading the PR, as for any other change.
- Who is allowed to edit a spec. That stays with the project's settings (the engineer cannot write
  under `specs/`).
- Whether the reason given is a good one. Only the owner can judge that.

## Journeys

1. **Nothing changed.** The PR leaves the spec as approved. The coverage list looks as it does
   today, and the criteria left out are listed with their reasons.
2. **A criterion is left out later.** The PR changes the spec so that a criterion that needed a
   scenario is now marked not testable by a scenario. The coverage list shows it as excluded and
   flags that the exclusion is new in this PR, with its reason, so the owner sees it.
3. **A reason is rewritten.** The PR changes the reason of an exclusion that was already approved.
   The list flags it and shows the old and the new reason.

## Assumptions

- "Approved" means the version of the spec on the PR's base branch. The spec reaches the base
  branch through its own spec-only PR, which the owner approves (the delivery
  flow), so what the base holds is what the owner approved.

## Acceptance criteria

- **AC1** When the PR changes a criterion so that it is excluded from the scenario check and the
  spec on the PR's base branch did not exclude it, the coverage list flags that criterion as
  excluded in this PR and shows its reason. (spec 007 AC9, the owner's question)
- **AC2** When the PR changes the reason of an exclusion the base branch already had, the coverage
  list flags it as changed and shows the old and the new reason. (edge case)
- **AC3** An exclusion that is the same on the base branch and in the PR is listed as before, with
  no flag. (spec 007 AC9)
- **AC4** When the spec does not exist on the base branch (the PR adds it), no flag is shown,
  because the spec itself is what the owner is approving. (edge case)
- **AC5** The flag is worked out by comparing the spec on the base branch with the spec in the PR.
  Wording inside the spec, such as "approved earlier", does not remove or add a flag. (edge case:
  the flag cannot be written away)
- **AC6** A flagged exclusion does not fail the check. The result passes or fails exactly as it
  does without the flag. (the owner chose to inform, not block)
- **AC7** The flag appears wherever the coverage list appears: on the PR after the test step, and in
  the project's checks on every push. (spec 007 AC4, AC5)
- **AC8** The comparison only reads the base branch's spec and changes no file. (spec 007 AC10)

## Decisions

- Inform, not block (AC6), per the owner on 2026-12-16. A later spec can make a flagged exclusion
  need the owner's approval on the PR if flags turn out to be missed.
- Builds on spec 007; it replaces none of its criteria.
