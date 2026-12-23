# Plan 057: The owner sees which step runs, technical design

Technical plan for `specs/057-the-owner-sees-which-step-runs.md`.

## How this can fail

**How it can fail**

- GitHub names a run before it starts, but the step is chosen inside the run today. So the step is
  chosen first and handed to the run that does it. When the choice is out of date by the time that run
  starts, the run does no work and starts a new one with the right name.
- A comment that starts work now needs a second run, because the first one only reads the comment. If
  GitHub refuses to start that second run, the feature would wait without a word. The harness then
  tells the owner in a message.
- A project whose own pipeline file is older does not know the new input, and GitHub refuses the start.
  The harness then starts the run the old way, without the name.
- The status comment says "running" after the run died. The clean-up job corrects it, and the next run
  corrects whatever the clean-up missed.
- The status comment is taken for a comment of the team, so a step that left nothing would look
  finished. It carries a hidden line of its own, and the check of step results leaves it out.

**Simpler ways**

- Name runs only after the issue. No second run is needed, but the owner still has to open each run to
  see the step, which is the complaint of issue #182.
- Show the state with labels. They exist already, but a label cannot link the run or name what is next.

## Promises

1. A run that does a step is named "#174: QA", and "#174: QA, round 2" from the second time on.
2. A run that reads a comment or a label is named "#180: reading a comment" or "#174: reading a label",
   and does no step of a feature.
3. When the step has changed since the run was named, that run does nothing and starts one with the right
   name. This counts towards the limit of runs in a row.
4. When GitHub refuses to start the run, the owner gets one message with the reason. With an older
   pipeline file the run starts without the name.
5. The issue has one status comment, and so has the PR once it exists. Both show the same text, and both
   are changed in place.
6. While a step runs, the comment shows the step, the link to its run and what normally follows, also
   when that is the owner's approval.
7. While the team waits for the owner, it says so and links the message that says what to do.
8. A waiting feature shows the one it waits behind. That is corrected for all waiting features each time
   another feature gets its turn.
9. After a run that died, was cancelled or found the pipeline switched off, the comment says "Stopped"
   and shows no step as running.
10. A status comment that cannot be read or written never stops a step. The log of the run has the
    sentence of the proof table.
11. Every step has one plain name in one list. The run names, the status comment and the first line of the
    run record use it. The hidden line keeps the short form, so old records stay readable.
12. Only the harness's own status comment is changed. A comment by someone else that looks like it is left
    alone.

## Changes

One PR.

- `core/steps.py`: the plain name of each step and what normally follows it, for a feature and for a bug.
- `core/status_comment.py` and `services/status_comment.py` (new): the text, and finding, writing and
  changing the comment.
- `services/pipeline.py`, `services/pipeline_run.py`, `cli/pipeline.py`: choose the step before the start,
  hand it over with the round, compare it at the start, and update the status at each change.
- `adapters/`: the start of a run with its name, and without it for an older file.
- `.github/workflows/step.yml`, `vidhi-pipeline.yml` here and in `project-template/`: the name of the run,
  the new input, and reading a comment apart from doing a step.
- `core/run_record.py`, `core/markers.py`, `core/step_result.py`: the plain name in the record, and the
  hidden line of the status comment.
- Product and system pages, the setup guide and the CHANGELOG. No new dependency and no new architecture
  decision.

## Reading of the spec

- An interview and an onboarding run start from a comment or label and do their step in the same run. They
  are named after the step, for example "#94: Interview", and so is a walkthrough that the owner asks for.
- The status comment shows the pipeline on GitHub. A step that the owner runs on their computer does not
  change it.
- Nothing runs when the owner merges, so the last text on a merged PR stays "Waiting for you" with the
  link to the message that said to merge.

## Tests

- AC1, Promise 1: the name for a first and a second round, for a feature and a bug.
- AC2, Promise 2: a test reads both pipeline files: the name for each event, and no step in that job.
- Promise 3: a step that changed between the choice and the start, and the limit of runs in a row.
- Promise 4: GitHub refuses the start; an older file that does not know the input.
- AC3, Promise 5: a feature from the spec to the merge has two status comments with the same text.
- AC4, Promise 6: the text for each step, with the step that follows, and before each approval.
- AC5, Promise 7: a stop on the issue and one on the PR, each with the right link.
- AC6, Promise 8: three features, of which the first finishes.
- AC7, Promise 9: the clean-up job, and the pipeline switched off.
- AC8, Promise 10: GitHub refuses to read, to create and to change the comment; the step still runs.
- AC9, Promise 11: every step has a name, and an old record is still read.
- Promise 12: a comment by someone else that has the hidden line.

## Risks

- Each comment that starts work costs one more short run on GitHub. It uses no Claude.
- The names in GitHub's own list are checked only by reading the workflow files. The first real run shows
  whether they are right.

## Rejected options

- One workflow for each step, as decided in issue #182.
- Changing the name of a run after its start. As far as I know, GitHub offers no way to do that.

## Non-behavioural criteria

- [ ] Lint, format, types, import layers and tests pass in CI.
- [ ] At least 80% of changed lines covered.
