# Plan 011: the pipeline runs on GitHub

- **Spec:** `specs/011-pipeline-on-github.md`
- **Status:** built in the PR that closes issue #20; not yet run on GitHub

## Shape

A caller (`vidhi-pipeline.yml`) starts `step.yml` on a `labeled` issue, a new issue comment and
`workflow_dispatch`. `step.yml` runs `harness-pipeline`, which holds every rule:

| Job | Command | What it does |
|---|---|---|
| accept | `harness-pipeline accept` | reads the event, checks who sent it, marks the feature queued |
| run | `harness-pipeline claim`, then `run` | takes the running or next feature, works out the next step, runs exactly one through `run_step`, then dispatches the next run or stops |
| cleanup | `harness-pipeline abort` | releases a feature whose run job died |

The run job has one concurrency group per repository with `queue: max`, so claiming and releasing
happen one at a time and no waiting run is dropped. A dispatched run names the feature it continues
(`feature=0` means "start the next one"), so there is only ever one chain of runs.

## State, all on GitHub

Labels on the feature's issue: `ai:pipeline` (started by the pipeline), `ai:queued`, `ai:running`,
`ai:pipeline-halted`, `ai:needs-human`. `ai:pipeline` on the PR tells the automatic review to skip
it. Queue order is the id of the `<!-- harness-pipeline v1 ... -->` comment that queued the feature.

The next step is not stored. `vidhi.core.pipeline.next_move` derives it from run records, the
ledger, the gate comments and the walkthrough markers, so a step run by hand counts too.

## Decisions

- A feature waiting at a gate is not running: it frees the slot, and queues again when the gate
  comment arrives.
- A producing step (tests, implement) that pushed nothing, or a step that would repeat with nothing
  changed, stops the feature. A restart by the owner tries it once more.
- At most 20 runs follow one another without an owner action.
- A bug runs `bug`, then the new step `bug-repro` (engineer), which opens the PR that closes the
  issue, then `bug-check`. A bug no criterion covers (`ai:needs-spec`) stops after triage.
- A PR that changes `.harness/` or `.claude/` is not worked on: it could change its own run.
- The continuation is dispatched with the workflow's `GITHUB_TOKEN` (`actions: write`); the agent
  App gets no Actions permission.

## Contract

- `vidhi.core.pipeline`: `PrState`, `Move`, `next_move(state, fresh=)`, `Trigger`,
  `read_trigger(event_name, event)`.
- `vidhi.services.pipeline`: `accept(context, trigger) -> Outcome`; queue reads.
- `vidhi.services.pipeline_run`: `claim`, `run_claimed`, `abort`.
- `vidhi.services.pipeline_plan`: `plan_feature`, the next move read from GitHub.
- `vidhi.adapters.github_pipeline.PipelineClient`: issues by label, PRs, PR files, dispatch.
- `vidhi.cli.pipeline`: `harness-pipeline accept|claim|run|abort`.

## Known limits

- A `ready` label added by Claude in an approver's own session cannot be told from the approver's.
- The project's test dependencies are not installed by the workflow; a runner command must do it.
- Unverified until the first run in a project: `queue: max` on a job of a reusable workflow, the
  dispatch with `GITHUB_TOKEN`, pushes with the App token from the checkout, and the text Claude
  prints when the subscription limit is reached.
