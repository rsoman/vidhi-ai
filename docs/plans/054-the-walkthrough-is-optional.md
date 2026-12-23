# Plan 054: The walkthrough is optional, technical design

Technical plan for `specs/054-the-walkthrough-is-optional.md`.

## How this can fail

**How it can fail**

- A project that already requires the walkthrough check moves to this version. If the check stays as it
  is, every PR is blocked for ever, because no walkthrough comes by itself. If its workflow is gone,
  the check never reports, and every PR is blocked too. So the workflow stays, and always passes.
- A walkthrough in the middle of the work changes what the pipeline does next. Some rules look at the
  last run of any step. So the pipeline leaves walkthrough runs out when it chooses its next move.
- The walkthrough and a team step run at the same time and wait for each other's comments. They take
  turns in the queue that GitHub already keeps for the pipeline.
- The health check calls the old workflow file a problem. A step does not start in a project with a
  problem, so nothing would run any more. It is a note.

**Simpler ways**

- Only take the walkthrough out of the pipeline, and let the owner run it on their computer. Smaller,
  but it breaks the owner's rule that a comment is enough.
- Let the pipeline treat `/walkthrough` as one more step of the feature. It reuses more code, but the
  feature would then have to remember where it was. A run beside the feature has nothing to remember.

## Promises

1. After a clean review, QA and page status the PR is marked ready, with the message of the spec's proof
   table. No walkthrough runs by itself.
2. `/walkthrough` from an approver starts one job that runs only the walkthrough step on that PR. It
   reads and changes no label of the feature, and starts no other run.
3. The job stands in the same queue as the pipeline's own runs, so it never runs beside a team step.
   When one is running, a reply says that the walkthrough starts after it.
4. A walkthrough run never changes the pipeline's next move, at any point of the work.
5. Each refusal of AC6 is one reply with its own reason. A comment that was edited starts nothing.
6. When the step fails, posts nothing or is cut off by GitHub, one comment says the sentence of the
   proof table, and no label changes.
7. On the computer `/vidhi:run` runs no walkthrough, and after `harness-step walkthrough` no "What you do
   now" message follows.
8. Setup copies no walkthrough workflow and asks for no walkthrough check. A check that the owner's
   ruleset already has stays, because removing it is the owner's choice.
9. The walkthrough check of this version always passes and says that it is not needed any more.
10. The health check adds a note, never a problem, that names the workflow file and the required check.
11. The guard stops the team from writing `/walkthrough`, as for every owner command.

## Changes

One PR.

- `core/pipeline.py`, `core/pipeline_state.py`, `services/pipeline_plan.py`: the finish without a
  walkthrough. The set of walkthrough commits goes away, and walkthrough runs are left out of the
  records.
- `core/commands.py`, `services/ask_walkthrough.py` (new), `cli/pipeline.py`: the command, its replies and
  `harness-pipeline walkthrough`.
- `.github/workflows/step.yml`: a job for the comment, which answers also while the pipeline is off, and
  one that runs the step.
- `services/walkthrough.py`: always passes. `project-template/`: without its caller.
- `services/github_settings.py`, `services/doctor.py`: required checks and the note.
- `services/tell_owner.py`; skills `run` and `walkthrough`.
- Product rows MERGE-1 to MERGE-4, `docs/system/`, the setup guide and the CHANGELOG. No new dependency
  and no new architecture decision.

## Reading of the spec

- The product page status still runs before the PR is finished, as today. The spec speaks only of
  review and QA.
- AC5 speaks of a running team step. GitHub runs one job at a time for the whole repository, so a step
  of another feature is waited for too, and the reply is the same.

## Tests

- AC1, AC2, Promise 1: a finished PR gives the exact message and the label, and no step.
- AC3, Promise 2: the comment on a PR at the plan gate runs only that step, on the latest commit.
- AC4, Promise 4: for each state of the pipeline's own tests, the next move is the same with a
  walkthrough run added at the end.
- AC5, Promise 3: the reply while a feature runs, and none when nothing runs; the workflow file puts
  the job in the pipeline's queue.
- AC6, Promise 5: someone else's comment, the owner's own PR, a closed PR, an issue, the pipeline off,
  an edited comment.
- AC7, Promise 6: a run that fails, one that posts nothing, and the clean-up job after a cut-off.
- Promise 7: the message after the step on the computer; the words of the `run` skill.
- AC8, Promise 8: an empty project set up; a project whose ruleset has the check.
- Promise 9: a PR of the team with no walkthrough passes.
- AC9, Promise 10: with the file, with the required check, with neither; the exit code stays 0.
- Promise 11: the guard refuses the command in a team run.

## Risks

- The jobs on GitHub are checked only by reading the workflow file in a test. The first real
  `/walkthrough` shows whether they work.
- A long queue makes the owner wait for a walkthrough. The reply says what it waits for.

## Rejected options

- Deleting the walkthrough workflow now. It would block projects that still require its check. It can go
  in a later version, once no project uses it.
- A label in place of the comment. The other requests of the owner are comments, and a label would have
  to be taken off again.

## Non-behavioural criteria

- [ ] Lint, format, types, import layers and tests pass in CI.
- [ ] At least 80% of changed lines covered.
