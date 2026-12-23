# Plan 045: Carry on the GitHub pipeline with one comment, technical design

Technical plan for `specs/045-run-next-on-the-github-pipeline.md`. The spec says what and why;
this plan says how.

## Contract

`/run-next` as the first line of a new comment on an issue or PR. Lines below it are the owner's
answers. It joins the owner command table, so the guard stops every team role from posting it.

The reply, always one comment:

| Case | Reply |
|---|---|
| not an approver's | ignored, and why |
| pipeline off | the pipeline is off |
| not started by the pipeline | label the issue `ready` |
| running or queued | which of the two |
| nothing to run | what the owner does next (the pipeline's usual stop message) |
| a step to run | queued, as today |

## Changes

- `core/commands.py`: the `RUN_NEXT` command.
- `core/pipeline_trigger.py`: a new `next` trigger, for comments on issues and on PRs.
- `services/pipeline.py`: accept it. Apply waiting `block` and ruling commands first, then ask
  what the feature's next move is; queue it only when there is a step to run, else post the move's
  message. This keeps "one reply" and starts no run for nothing.
- `services/pipeline_plan.py`: the restart line in every stop message names `/run-next`.
- `skills/spec/SKILL.md`: an approver's `/run-next` comment holds answers to the questions.
- `.github/workflows/step.yml`: `accept` also runs for `/run-next`, also while the pipeline is off
  (to say so). A new `vidhi_ref` input, defaulting to the release tag, replaces the fixed tag in
  every checkout, as `architecture.yml` already does. `release.py` stamps the default.
- `.github/workflows/vidhi-pipeline.yml` (new): vidhi-ai's own caller. It uses `./` and
  `vidhi_ref: ${{ github.sha }}`, so the harness is the default branch's, never a PR's.
- `.harness/project.toml`: the engineer may also write `skills/`, `agents/`, `project-template/`,
  `pyproject.toml`, `docs/setup-guide.md` and `CHANGELOG.md` (owner, 2026-12-22; not in the spec).
  Safe because the harness that runs is the default branch's and the owner merges.
- Docs: setup guide, technical design, the Build page, CLAUDE.md's first paragraph, CHANGELOG.
- No new dependency and no new architecture decision.

## Checks

- C1 (AC12): every vidhi checkout in `step.yml` uses `vidhi_ref`, and vidhi-ai's caller passes
  the commit of the default branch.
- C2 (AC8): the guard refuses `/run-next` from each team role.
- C3 (AC1, AC11): the project template's caller is unchanged.

## Tests

- AC1 to AC11: scenarios through `harness-pipeline accept` with the fake GitHub.
- AC2, AC3: also a skill text test and the stop message.
- AC12: workflow text tests, like the other workflow tests.

## Risks

- The GitHub pipeline has no real run that I know of. Expect problems in the first one that no
  test here can show.
- On a public repository anyone can write `/run-next`. They get a reply and nothing runs, so the
  cost is noise, not Claude usage.

## Rejected

- Restart on any comment: a second comment would pay for a second run.
- Queue first and let the run say there is nothing to do: two replies and a wasted run.

## Non-behavioural criteria

- [ ] Lint, format, types, import layers and tests pass in CI.
- [ ] At least 80% of changed lines covered.
