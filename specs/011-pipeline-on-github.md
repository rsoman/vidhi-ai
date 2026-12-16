# 011: The pipeline runs on GitHub from the owner's label and gate comments

- **Status:** approved (spec PR #37 merged 2026-12-15); built in the PR for issue #20, plan 011
- **Owner:** Claude-generated
- **Phase:** v0.2.0 (milestone 1 on GitHub: everything before Vaikhari moves onto the harness)
- **Technical plan:** `docs/plans/011-pipeline-on-github.md` (written after the ACs are approved)
- **Source:** issue #20, spec 002 AC27 and AC30, ADR 0001 section 5, specs 004, 006 and 009.

## Goal

The owner labels an issue ready and the team runs on GitHub up to the next gate, then carries on
after each gate comment the owner posts, without anyone running a step by hand. Only the owner's
own label and comments start work, one feature runs at a time, and one setting switches it all off.
This is spec 002 AC30, made concrete.

## Who it is for

- **The owner**, who wants to raise and approve work from GitHub, including from a phone, and come
  back to a PR that is ready for the next decision.

## Out of scope

- The independent review on every PR (spec 004). The pipeline runs its own review step and does not
  replace that workflow.
- The design steps, which run in claude.ai sessions (ADR 0002). The pipeline stops before design and
  carries on after `/approve-design` (spec 009).
- Issue intake (`/vidhi:issue`), which is an interview with the owner (spec 005).
- Running more than one feature at a time (spec 002 AC30).

## Journeys

1. **Start.** The owner labels an issue ready. The product owner writes the spec (or, for a bug,
   the lead engineer triages it) and the pipeline stops at the first gate, saying what the owner
   needs to do.
2. **Approve and watch.** The owner comments `/approve-spec`. For a spec with no screen changes,
   the team writes the tests, reviews them, settles test findings, implements, reviews, runs QA and
   settles findings, each as its own run, until the next gate or a clean PR with a walkthrough. For
   a spec that changes screens, it stops for design, and carries on after `/approve-design`.
3. **Rule and continue.** When findings are disputed, the pipeline stops. Once the owner's `/uphold`
   and `/dismiss` comments (spec 006) have ruled on every dispute, one fix round starts. After the round cap, the owner's
   `/fix` grants one more.
4. **Wait your turn.** A second issue labelled ready while a feature is running waits. The owner
   sees it is queued and behind which feature.
5. **Switch off.** The owner turns the pipeline off with one setting. Nothing new starts; steps can
   still be run by hand.

## Assumptions

- The pipeline runs on the owner's Claude subscription, like spec 004's review. A whole feature
  uses many runs' worth of the shared limits.
- Steps on GitHub behave exactly as the same steps run by hand (spec 002 AC27), so this spec adds
  only when they start, not what they do.

## Acceptance criteria

Sources: issue #20, spec 002 AC27 and AC30, ADR 0001 section 5, specs 004, 006 and 009. Questions
for the owner are marked **Owner decision** with the recommended answer written into the AC.

### What starts work

- **AC1** An approver labelling an issue ready starts the pipeline on it: a spec for a feature, or
  the bug step for a bug. (spec 002 AC30, issue #20)
- **AC2** An approver's `/approve-spec` on a spec PR continues the pipeline: to the tests for a spec
  that changes no screens, or to a stop for design for one that does. An approver's
  `/approve-design` continues it to the tests. (spec 002 AC8, spec 009)
- **AC3** An approver's `/fix` on a PR the pipeline is working on starts the next fix round, within the
  round limits of spec 002 AC21. `/uphold` and `/dismiss` start a fix round only once no dispute on
  the PR is left open, and then exactly one round, however many comments the owner ruled in.
  (issue #20, spec 006 AC15; owner, 2026-12-15: no fix round per ruling)
- **AC4** The same label or comments from anyone who is not an approver, from the agent App,
  or written by Claude in an approver's session start nothing and use no Claude work. A gate comment
  from them gets the same reply it gets today; a label from them is noted on the issue. (spec 002
  AC24, spec 001 AC13; public repositories: anyone can comment)

### How it runs

- **AC5** Each step runs as its own run, through the harness's step runner, with the same rules,
  safety limits, turn cap, model and records as when run by hand. (ADR 0001 section 5, spec 002
  AC27)
- **AC6** The pipeline runs steps until the next gate and stops there, with one comment saying what
  the owner needs to do. It never passes a gate. (spec 002 AC27)
- **AC7** Only one feature runs at a time per project. A feature started while another runs waits,
  is never dropped, and the issue says it is queued and behind which feature. Queued features start
  in the order they were started. (spec 002 AC30)
- **AC8** While the pipeline is working on a PR, the automatic review of spec 004 does not review
  that PR as well, so a PR is never reviewed twice for the same change. (edge case, spec 004)

### When something goes wrong

- **AC9** When a step fails, refuses or runs out of turns or time, the pipeline stops on that
  feature, says on the PR or issue which step stopped and why, and labels it as needing the owner.
  The next queued feature then starts. (spec 002 AC27, edge case)
- **AC10** When Claude refuses the subscription token, or the subscription's limit is reached, the
  pipeline stops, says so, and starts no further steps for any feature until the owner restarts it.
  (edge case: no point burning through the queue on a refused token)
- **AC11** A closed issue or PR, or an issue the product owner refused, runs nothing, and a waiting
  feature whose issue or PR was closed is dropped from the queue. (spec 002 AC27)
- **AC12** The owner restarts a stopped feature by removing and re-adding the ready label on its
  issue, or by the gate comment it was waiting for. (edge case)

### Switch and setup

- **AC13** One project setting turns the pipeline off and on. While off, no label or comment starts a
  step; steps run by hand still work. Turning it on does not replay what happened while it was off.
  (spec 002 AC30)
- **AC14** **Owner decision.** The pipeline is off in a project that has just set up the harness until the owner turns it
  on. (recommended: a project should see one feature through by hand before its subscription runs
  unattended)
- **AC15** A project adds the pipeline with one small caller file and the settings the setup guide
  lists. The caller holds no pipeline logic. The release that ships it updates the setup guide and
  the upgrade notes. (ADR 0001 section 5, spec 003 AC4)

## Decisions

- Spec 002 AC30 (v1.1) and the automation design in `docs/system/technical-design.md`: one pipeline
  run at a time per project, queued not cancelled.
- Depends on spec 006 (rulings by comment) for AC3, spec 009 (design gate) for AC2, and spec 004 for
  the GitHub setup and AC8. This spec goes last in v0.2.0 for that reason.
- **Owner decision needed on AC14.** Recommended off by default. The alternative, on by default,
  means labelling an issue ready in a fresh project starts spending the subscription at once.
