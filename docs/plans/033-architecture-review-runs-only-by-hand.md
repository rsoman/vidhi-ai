# Plan 033: The architecture review runs only when an approver starts it, technical design

Technical plan for `specs/033-architecture-review-runs-only-by-hand.md`. Tests are tagged
`spec033_ACn` in `tests/test_review_by_hand_only.py`. No new dependency. ADR 0009 amends ADR 0008.

## Changes

- `.github/workflows/architecture.yml`: the `remind` job and the pull request conditions of the
  `settings` job are gone (AC1, AC2). `raise` stays (AC4).
- Both callers (`project-template/` and vidhi-ai's own): no `pull_request_target` trigger (AC2, AC6).
- Removed: `services/architecture_remind.py`, the `remind` command and its `--pr`/`--release`
  options, `reminder_due`, `release_due`, the reminder marker, `MergedPull`, and the merged-PR and
  release reads of the architecture client (AC1).
- `core/architecture_settings.py`: `remind_after` is no longer read, so any value is ignored;
  `unused_settings` names it, and `harness-doctor` prints a note without failing (AC5).
- `docs/setup-guide.md`: the public-repository policy covers only `vidhi-review.yml`; the
  reminder paragraph is gone (AC3).
- Removed tests: the reminder's own tests (spec 014 AC4, removed by this spec). Changed tests: the
  caller and workflow tests now check that no pull request event is listed.
