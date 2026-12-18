# Plan 024: The owner's allow comments re-run the test guard at once, technical design

Technical plan for `specs/024-allow-comments-rerun-the-test-guard.md` (issue #93). The spec says
what and why; this plan says how. Tests are tagged `spec024_ACn`. No new dependency. A decision
record is proposed below because projects change their caller.

Drafted together with the spec at the owner's request (2026-12-18), ahead of the AC approval. It is
checked again once the ACs are approved, and changed if they change.

This plan is a change record. The current design lives in `docs/system/`.

## Cause

The project's caller (`project-template/.github/workflows/vidhi-test-guard.yml`) listens only to
`pull_request` (`opened`, `synchronize`, `reopened`, `labeled`). An approver's comment is an
`issue_comment` event, so nothing runs. The reusable `test-guard.yml` also reads
`github.event.pull_request.base.sha` and checks out the PR, which an `issue_comment` run does not
have, and a check started by a comment would attach to the default branch, not the PR's commit.

## Contract

On `issue_comment` (`created`), the caller calls the reusable workflow's new `rerun` job instead of
`test-guard`:

1. The job runs only when the comment is on a PR and starts with `/allow-test-change` or
   `/allow-protected-change` (a job-level `if`, so other comments end at once).
2. It runs `harness-test-guard rerun --pr N --comment ID`, which:
   - checks that the comment's author is an approver writing for themselves
     (`is_approver_comment`, as `_owner_said` uses it: an approver's login and no Claude footer),
     and that the PR is open;
   - finds the latest `vidhi test guard` workflow run whose head is the PR's head commit;
   - asks GitHub to re-run it (`POST /repos/{repo}/actions/runs/{id}/rerun`). The re-run keeps its
     `pull_request` event, so the check attaches to the PR's commit and reads the new comment;
   - with no such run, or when GitHub refuses (403: the caller lacks `actions: write`), posts one
     note naming the missing setting.
3. The caller's permissions add `actions: write` for the `rerun` job only.

## Changes

- `project-template/.github/workflows/vidhi-test-guard.yml`: add `issue_comment: types: [created]`;
  route `test-guard` to pull request events and `rerun` to comments; `actions: write` on `rerun`.
- `.github/workflows/test-guard.yml`: a `rerun` job, as above, using the job's `GITHUB_TOKEN`.
- `src/vidhi/cli/test_guard.py`: a `rerun` subcommand.
- `src/vidhi/services/test_guard.py`: `rerun_for_comment(...)`, with the author check from
  `is_approver_comment`.
- `src/vidhi/adapters/github_rest.py`: list workflow runs for a head commit, re-run a run.
- `src/vidhi/services/doctor.py`: name the missing trigger
  and permission (AC7).
- `docs/setup-guide.md` and `CHANGELOG.md`: the caller change, marked as one projects must make.
- `docs/product/build.md`: BUILD-24 to BUILD-26 planned (this PR); marked built with the code.
- A decision record (ADR 0008), proposed: the test guard caller gets `actions: write` on one job
  so that a comment can re-run the guard. The owner approves it with the plan.

## Alternatives considered

- Re-apply a label from a comment-triggered job: a label added with the workflow's own token
  starts no new workflow run, so it would need the agent App's key in the test guard. Rejected: it
  widens where the key is used.
- Post a commit status from the comment run: a second, separate check that the branch rule would
  also have to require. Rejected: two checks for one guard.
- Leave it and document "push again": the status quo the issue reports.

## Checks

- C1 (AC1, AC2): an approver's comment with a test guard run on the head commit: one re-run
  request for that run.
- C2 (AC3, AC5): a non-approver, the agent App, a Claude-footer comment, and an edited comment:
  no request.
- C3 (AC4): a comment on a plain issue or a closed PR: no request.
- C4 (AC6): GitHub answers 403: one note naming `actions: write`; no traceback.
- C5 (AC7): the health check on a caller without `issue_comment` names it.
- C6 (AC8): the existing caller tests pass for pull request events.

Tests go in `tests/test_port4_review_round2.py` (service) and `tests/test_workflows.py` (the
caller files), written first and shown failing.

## Risks

- `actions: write` lets that job cancel or re-run other workflows in the project. It is limited to
  the one job, and the job runs only the harness's own command.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.
