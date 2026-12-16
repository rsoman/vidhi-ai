# 010: Weekly metrics run on GitHub

- **Status:** approved and built, plan 010 (spec PR #36 merged 2026-12-15; AC3, AC4, AC5 and AC10 amended 2026-12-16)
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
   With a start date, the files for that period are kept with that run and the weekly files are
   left as they are.
3. **It fails.** GitHub refuses access or limits the rate. The run fails with a message saying
   what failed, and the last good file stays as it was.
4. **Look back.** The owner opens an earlier week's file to compare.

## Assumptions

- The run uses no Claude model and costs nothing from the subscription. It only reads GitHub and
  writes the file.
- To write the metrics files, the run needs one key of its own, which the owner adds once. GitHub
  does not let a personal repository name the workflow itself as the only writer (tested
  2026-12-16).
- The project's repository is public, or on a GitHub plan that gives a private repository branch
  rules and secrets limited to one branch. AC5 and AC10 rely on both.

## Acceptance criteria

Sources: issue #21, spec 002 AC32 to AC35 and AC45, ADR 0001 section 5.

- **AC1** A project gets a weekly metrics run by adding one small caller file. The caller sets the
  schedule and holds no metrics logic. (issue #21, ADR 0001 section 5)
- **AC2** The owner can start the same run by hand at any time, and can choose the start date of the
  period it covers. (issue #21: input `since`)
- **AC3** Each run writes the metrics file of spec 002 AC32 and the export of spec 002 AC45, for this
  project only. A run with a start date covers the PRs opened since then and keeps its files with
  that run for 90 days, leaving the kept files of AC4 as they are. (spec 002 AC32, AC45, AC35)
- **AC4** The files are kept on a branch of the project used only for metrics,
  never on the default branch, so no pull request and no owner review is needed each week. Each run
  without a start date that changes the files adds one commit, so every earlier week stays readable in that branch's
  history. (issue #21: "where the metrics file is committed and under which identity")
- **AC5** No team member can change the metrics files or their history; only the metrics run writes
  them. The owner, as repository admin, can. (spec 002 AC33 trust, spec 001 AC12)
- **AC6** A run that finds no change from the last run adds no commit. (edge case)
- **AC7** The run's summary lists the kinds of finding seen on 3 or more PRs, and the number of PRs
  read. (spec 002 AC34)
- **AC8** When GitHub access is missing, refused or rate limited, or a PR is marked as both
  AI-built and hand-built, the run fails with a message saying which, and the files from the last
  good run stay as they were. (spec 002 AC33)
- **AC9** A project with no pull requests in the period gets files with no rows, and the summary
  says no PRs were found. (edge case)
- **AC10** The run uses no Claude model. Its only secret is one key that lets it write to the
  project's repository, added once by the owner and available only to runs on the default branch.
  (ADR 0001 section 5, issue #21)
- **AC11** The run uses exactly the harness version the project pins. (spec 001 AC2, AC17)
- **AC12** The release that ships this workflow adds the caller and any repository setting it needs
  to the setup guide and the upgrade notes. (spec 003 AC4, spec 001 AC18)

## Decisions

- ADR 0001 section 5: reusable `metrics.yml`, input `since`, weekly schedule in the
  caller.
- Owner, 2026-12-16: the files go on a metrics-only branch (AC4). Weekly pull requests and
  files kept only with a run were rejected: the first costs a review every week, the second keeps no
  long history.
- Owner, 2026-12-16: a run with a start date does not replace the kept files (AC3).
- Owner, 2026-12-16: the run writes the branch with a key of its own (AC5, AC10), because GitHub
  refused to name the workflow as the writer. This narrows ADR 0001 section 5, which said no
  secrets.
