# 041: A bug can be tied to a product page criterion

- **Status:** built (issue #96)
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #96)
- **Technical plan:** `docs/plans/041-a-bug-can-break-a-product-page-criterion.md` (written by the
  engineer after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #96; the owner's answer of 2026-12-22 in the project thread (option B).

## Goal

A bug in behaviour that was built before the project had specs goes through the bug flow like any
other, because the product page criterion it breaks is enough to tie it to.

## Words this spec adds

- **Page criterion:** a numbered criterion on a product page, such as `BUG-1`.

## Who it is for

- **The owner** of a project that already had code before it used the harness.

## Out of scope

- Writing specs for code that already exists. The owner chose page criteria instead.
- Changing how a bug is reproduced and fixed once it is tied to a criterion.

## Journeys

1. **Describe.** The onboarding step writes each behaviour on a product page as a page criterion.
2. **Report.** The owner reports a bug in one of those behaviours.
3. **Fix.** The bug step names the page criterion, and the bug goes on to reproduction, fix, review,
   QA and merge as today.

## Assumptions

- A spec remains the record of a change. A later spec that changes behaviour names the page
  criterion it replaces.

## Acceptance criteria

- **AC1** The onboarding step writes each behaviour as a page criterion with an id that no product
  page uses yet, marked as existing behaviour. (owner's answer 2026-12-22; spec 036, spec 040)
- **AC2** The bug step ties a bug to a spec AC or to a page criterion, and its triage comment names
  the id. (owner's answer 2026-12-22; changes spec 002 AC25)
- **AC3** When a page criterion comes from a spec AC, the triage comment names both. (edge case:
  the two must not be read as two different behaviours)
- **AC4** A bug that breaks neither a spec AC nor a page criterion goes back to the product owner,
  and the comment says that neither covers it. (spec 002 AC25)
- **AC5** Only a page criterion already on the default branch counts; one added by the bug's own PR
  does not. (negative case)
- **AC6** A criterion marked not yet working with a linked bug issue counts for that bug. (spec 036
  AC8)
- **AC7** A criterion still planned because it was never built does not count, and the bug step
  says it is not built yet. (negative case)
- **AC8** A bug PR tied to a page criterion is not failed or given a finding for naming no spec.
  (spec 007 AC6; spec 002 AC26)
- **AC9** The test review, code review and QA of such a PR judge it against the named page
  criterion. (spec 002 AC11, AC14, AC15)
- **AC10** When the fix merges, the product page shows the criterion as built. (spec 002 AC40)
- **AC11** A later spec that changes a page criterion names it, and the product page keeps the old
  wording in its history. (spec 005 AC15)

## Decisions

- Owner, 2026-12-22: product page criteria count for bugs; no baseline specs.
