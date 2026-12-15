# 010: Weekly metrics run on GitHub

- **Status:** draft (awaiting the owner's approval of the ACs)
- **Owner:** Claude-generated
- **Phase:** v0.2.0 (milestone 1 on GitHub: everything before Vaikhari moves onto the harness)
- **Technical plan:** `docs/plans/010-weekly-metrics-on-github.md` (written after the ACs are
  approved)
- **Source:** issue #21, spec 002 AC32 to AC34 and AC45, ADR 0001 section 5.

## Goal

Each project gets its metrics file brought up to date every week on GitHub, without the owner
running anything, so the owner can see where defects come from and where tokens go. The file is
kept where the team cannot change it, earlier weeks stay readable, and a failed run never replaces a
good file.

## Who it is for

- **The owner**, who reviews the team's results weekly and cleans up recurring findings monthly.

## Out of scope

- What the metrics measure: unchanged from spec 002 AC32 to AC34.
- A dashboard or a database for the metrics (spec 002, M2).
- Comparing projects with each other: each project's metrics stay its own (spec 001 AC16).

## Journeys

1. **Every week.** On the project's schedule, the metrics run reads the project's pull requests and
   updates the metrics file. The run's page shows a short summary: how many PRs, and the kinds of
   finding seen on 3 or more PRs.
2. **On demand.** The owner starts the same run by hand, for example before a monthly clean-up.
3. **It fails.** GitHub refuses access or limits the rate. The run fails with a message saying
   what failed, and the last good file stays as it was.
4. **Look back.** The owner opens an earlier week's file to compare.

## Assumptions

- The run uses no Claude model and costs nothing from the subscription. It only reads GitHub and
  writes the file.
- The run needs no secret beyond the access every GitHub workflow gets for its own repository (ADR
  0001 section 5).

## Acceptance criteria

Sources: issue #21, spec 002 AC32 to AC35 and AC45, ADR 0001 section 5. Questions for the owner are
marked **Owner decision** with the recommended answer written into the AC.

- **AC1** A project gets a weekly metrics run by adding one small caller file. The caller sets the
  schedule and holds no metrics logic. (issue #21, ADR 0001 section 5)
- **AC2** The owner can start the same run by hand at any time, and can choose the start date of the
  period it covers. (issue #21: input `since`)
- **AC3** Each run writes the metrics file of spec 002 AC32 and the export of spec 002 AC45, for this
  project only. (spec 002 AC32, AC45, AC35)
- **AC4** **Owner decision.** The files are kept on a branch of the project used only for metrics,
  never on the default branch, so no pull request and no owner review is needed each week. Each run
  that changes the files adds one commit, so every earlier week stays readable in that branch's
  history. (issue #21: "where the metrics file is committed and under which identity")
- **AC5** No team member can change the metrics files or their history; only the metrics run writes
  them. (spec 002 AC33 trust, spec 001 AC12)
- **AC6** A run that finds no change from the last run adds no commit. (edge case)
- **AC7** The run's summary lists the kinds of finding seen on 3 or more PRs, and the number of PRs
  read. (spec 002 AC34)
- **AC8** When GitHub access is missing, refused or rate limited, or a PR is marked as both
  AI-built and hand-built, the run fails with a message saying which, and the files from the last
  good run stay as they were. (spec 002 AC33)
- **AC9** A project with no pull requests in the period gets files with no rows, and the summary
  says no PRs were found. (edge case)
- **AC10** The run uses no Claude model and no secret beyond the workflow's own access to the
  project's repository. (ADR 0001 section 5, issue #21)
- **AC11** The run uses exactly the harness version the project pins. (spec 001 AC2, AC17)
- **AC12** The release that ships this workflow adds the caller and any repository setting it needs
  to the setup guide and the upgrade notes. (spec 003 AC4, spec 001 AC18)

## Decisions

- ADR 0001 section 5: reusable `metrics.yml`, input `since`, no secrets, weekly schedule in the
  caller.
- **Owner decision needed on AC4.** Options:
  - (a) A metrics-only branch, written by the run itself (recommended, written in). No weekly PR,
    full history, nothing on the default branch. The plan must make AC5 hold. By default the
    agent App can write any unprotected branch, so the branch needs a rule that only the metrics run
    may push to it. Whether GitHub's branch rules can name that run as the only writer is not
    verified yet; the plan checks it first.
  - (b) A weekly pull request to the default branch. Full history, but it costs you a review and a
    merge every week, and the agent App would need to open it.
  - (c) Saved only with the run, as a downloadable file. The team can't touch it, but GitHub keeps
    run files for a limited time (90 days by default, and no longer on a public repository), so
    there is no long history. On a public repository the file is
    public, which matters little here: it holds the same data the PR comments already show.
