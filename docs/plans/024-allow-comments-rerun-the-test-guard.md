# Plan 024: The owner's allow comments re-run the test guard at once, technical design

Technical plan for `specs/024-allow-comments-rerun-the-test-guard.md` (issue #93). The spec says
what and why; this plan says how. Tests are tagged `spec024_ACn`. No new dependency and no new
decision record: the re-run uses a permission the pipeline file already has.

Drafted together with the spec at the owner's request (2026-12-18), ahead of the AC approval, and
redrafted the same day after the owner chose to put the re-run in the pipeline file. It is checked
again once the ACs are approved, and changed if they change.

This plan is a change record. The current design lives in `docs/system/`.

## Cause

The project's test guard file (`project-template/.github/workflows/vidhi-test-guard.yml`) listens
only to `pull_request` (`opened`, `synchronize`, `reopened`, `labeled`). An approver's comment is
an `issue_comment` event, so nothing runs. A check started by a comment would also attach to the
default branch, not the PR's commit.

## Why the pipeline file

The project's pipeline file (`project-template/.github/workflows/vidhi-pipeline.yml`) already
listens to `issue_comment: created` and already grants `actions: write`, so that the pipeline can
start its own next run. Its jobs live in vidhi's reusable `.github/workflows/step.yml`. A new job
there can re-run the test guard with the workflow's own token, and the project changes no file
beyond the usual version update (AC8). The test guard file keeps its read-only permissions.

## Contract

A new job `rerun-guard` in `.github/workflows/step.yml`:

1. Its `if` takes `issue_comment` events on a PR whose body starts with `/allow-test-change` or
   `/allow-protected-change`, so every other comment ends at once (AC4). It does not test
   `inputs.pipeline`, so it runs with the pipeline on or off (AC7). It is not part of `accept`, so
   it never queues a feature.
2. It checks out vidhi at `vidhi_ref` only, never the PR's code, takes the PR and comment numbers
   from the event through `env`, and runs
   `harness-test-guard rerun --pr N --comment ID` with the job's own `GITHUB_TOKEN`.
3. `rerun` then:
   - checks that the comment is new (the event's action is `created`, AC5), that its author is an
     approver writing for themselves (`is_approver_comment`, as `_owner_said` uses it: an approver's
     login and no Claude footer, AC3), and that the PR is open (AC4);
   - finds the latest `vidhi test guard` workflow run whose head is the PR's head commit;
   - asks GitHub to re-run it (`POST /repos/{repo}/actions/runs/{id}/rerun`). The re-run keeps its
     `pull_request` event, so the check attaches to the PR's commit and reads the new comment
     (AC1, AC2);
   - with no such run, or when GitHub refuses, posts one comment on the PR that says so and what to
     do, such as pushing again or pressing Re-run on the check (AC6).
4. Concurrency group `vidhi-rerun-guard-${{ github.repository }}-${{ github.event.issue.number }}`,
   `cancel-in-progress: true`, so two quick comments ask for one re-run.

## Changes

- `.github/workflows/step.yml`: the `rerun-guard` job above, with a comment saying why it ignores
  the pipeline switch.
- `src/vidhi/cli/test_guard.py`: a `rerun` subcommand.
- `src/vidhi/services/test_guard.py`: `rerun_for_comment(...)`, with the author check from
  `is_approver_comment`.
- `src/vidhi/adapters/github_rest.py`: list workflow runs for a head commit, re-run a run.
- `src/vidhi/services/doctor.py`: name a missing `vidhi-pipeline.yml` and say that the allow
  comments need it (AC8).
- `docs/setup-guide.md`: the pipeline file is needed for the allow comments to re-run the guard,
  even with the pipeline off.
- `docs/system/technical-design.md`: the new job and subcommand, in the same PR as the code.
- `docs/product/build.md`: BUILD-24 to BUILD-26 planned (this PR); marked built with the code.
- No change to `project-template/.github/workflows/vidhi-test-guard.yml` or
  `vidhi-pipeline.yml` beyond the release's version stamp.

## Alternatives considered

- A comment trigger and `actions: write` on one job of the test guard file: works without the
  pipeline file, but every project edits its test guard file and grants a new permission, with a
  decision record for it. Rejected by the owner on 2026-12-18.
- Re-apply a label from a comment-triggered job: a label added with the workflow's own token
  starts no new workflow run, so it would need the agent App's key. Rejected: it widens where the
  key is used.
- Leave it and document "press Re-run": the status quo the issue reports.

## Checks

- C1 (AC1, AC2): an approver's comment with a test guard run on the head commit: one re-run
  request for that run.
- C2 (AC3, AC5): a non-approver, the agent App, a Claude-footer comment, and an edited comment:
  no request.
- C3 (AC4): a comment on a plain issue or a closed PR: no request.
- C4 (AC6): no guard run on the head commit, and GitHub answering 403: one comment each; no
  traceback.
- C5 (AC7, AC9): the workflow test reads `step.yml`: `rerun-guard`'s `if` does not test the
  pipeline switch, and `accept`, `run` and `cleanup` are unchanged.
- C6 (AC8): the health check on a project without `vidhi-pipeline.yml` names it; the caller files'
  existing tests pass unchanged.
- C7: one manual run on a test PR, recorded on the code PR, showing that a re-run requested with the
  workflow's own token starts and attaches to the PR's commit.

Tests go in `tests/test_port4_review_round2.py` (service), `tests/test_workflows.py` and
`tests/test_doctor.py`, written first and shown failing.

## Risks

- Not yet confirmed: that GitHub starts a re-run requested with the workflow's own token. GitHub
  does not start new runs from most events that this token causes; the pipeline already relies on
  the token for its own dispatch, and C7 checks the re-run before the code PR merges. If it fails,
  the job falls back to the comment of AC6, and the owner decides the next step.
- The `rerun-guard` job runs with `actions: write`, which the pipeline file already grants to all
  its jobs. The job checks out no PR code and runs only vidhi's own command.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.

## Changes while building

- Two tokens, not one. The pipeline file gives the workflow's own token only read access to issues
  and PRs, so it cannot post the comment of AC6. The job takes the agent App's token too, as the
  other pipeline jobs do: the App reads the PR and the comment and posts; the workflow's own token
  (`VIDHI_DISPATCH_TOKEN`, as for dispatch) only asks for the re-run. The job therefore needs the
  App's variable and secret, which the pipeline file already passes.
- The comment is read back from GitHub by its id, so its author and text come from GitHub, not
  from the workflow's environment.
- A test guard run that has not finished is not re-run (GitHub refuses that); it gets the AC6
  comment, which says to press Re-run once it ends.
- The health check skips the pipeline file for vidhi-ai itself, as it skips the plugin pin, because
  vidhi-ai runs its own workflows, not the project template's.
- The adapter methods went into `vidhi.adapters.github_pipeline` (`comment`, `latest_run`, `rerun`)
  rather than `github_rest`, which is near the 300-line limit; the protocols are `GuardRuns` and
  `CommentReader` in `vidhi.core.github`.
- Tests: the service, adapter and command in `tests/test_guard_rerun.py`, the workflow in
  `tests/test_pipeline_workflow.py` (where step.yml is already checked), the health check in
  `tests/test_doctor.py`. The three command tests were added after the code, for coverage of the
  wiring; every AC test was written first and shown failing.
- C7 (a manual run on a real PR) can only happen once a release carries the `rerun` command,
  because `step.yml` checks out vidhi at its released version. It is the first thing to check on
  that release.
