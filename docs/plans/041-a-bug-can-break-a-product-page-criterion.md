# Plan 041: A bug can be tied to a product page criterion, technical design

Technical plan for `specs/041-a-bug-can-break-a-product-page-criterion.md` (issue #96). Tests are
tagged `spec041_ACn`. No new dependency and no new decision record.

This plan is a change record. The current design lives in `docs/system/`.

## Page criteria

A product page already lists criteria as table rows `| Id | Criterion | Source | Status |`. A page
criterion from onboarding has `existing behaviour` at the start of its Source cell (AC1). Its
status is `built`, `planned`, or `not yet working (bug #N)` once a bug issue is linked (spec 036
AC8).

- `core/page_criteria.py`: reads the rows of a page; `counts_for_bug(status)` (built, or not yet
  working with a linked bug issue, count; planned does not: AC6, AC7); `spec_acs(source)` names the
  spec ACs a Source cell cites, so a criterion that comes from a spec AC names both (AC3);
  `next_id(prefix, pages)` gives an id no page uses (AC1).
- `services/page_criteria.py`: reads the pages of a base ref with git, so a criterion added by the
  bug's own PR is never seen (AC5).
- `cli/page_criteria.py`: `harness-page-criteria find <id> --base <ref>` prints the verdict and
  the names to use (exit 0 counts, 1 does not), and `next-id <prefix> --base <ref>`.

## Skills

`skills/bug`, `bug-repro`, `review-tests`, `review`, `qa` and `onboard` say what to do (AC1, AC2,
AC4, AC9, AC10, AC11). The `bug` skill's triage comment names the id (and the spec AC when the
Source cites one); with neither, it labels the issue `ai:needs-spec` as before.

## Marking the page built (AC10)

The engineer cannot write `docs/product/` and QA writes nothing, so a new product-owner step,
`page-status` (`skills/page-status`), runs once on a bug PR after review and QA are clean
(`core/pipeline._build`, before the walkthrough). It flips only the row's status from `not yet
working` to `built`, or changes nothing when the bug names a spec AC only. Its commit moves the
head, so review and QA count a run on the commit the step started from, while no `implement` or
`fix` run came after it; a later code change brings both back.

## Checks that need no change

- AC8: the coverage check waits until the tests step has run (`check_pr`), and a bug PR has none, so
  it is neither failed nor given a finding for naming no spec. One test keeps this true.

## Checks

- C1 (AC1, AC3, AC5, AC6, AC7): the parser, the id finder and the git read, on plain data and a
  real repository.
- C2 (AC8): `check_pr` on a bug PR with no spec.
- C3 (AC2, AC4, AC9, AC10, AC11): skill text.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.
