# Metrics

Every run measured, and a weekly file to improve the team.

## Users

The project owner, who approves at the gates and merges; later, other approvers the project names.

## Journeys

- **Improve the team.** Weekly, the owner runs one command and gets a metrics file: how each PR went, what it cost in tokens, and how much was rework. ([spec 002 journey 9](../../specs/002-harness-v1.md#journeys))
- **Weekly on GitHub.** The metrics run updates the project's metrics file every week without the owner running anything, keeps earlier weeks readable, and never replaces a good file with a failed run. ([spec 010 journeys](../../specs/010-weekly-metrics-on-github.md#journeys))
- **See where mistakes start.** Each finding names the step that caused it, which the owner can correct, and each requirement shows how many questions were asked before building. ([spec 038 journeys](../../specs/038-each-finding-names-its-root-step.md#journeys))

## Current criteria

| Id | Criterion | Source | Status |
|---|---|---|---|
| MET-2 | The weekly metrics file has one row per PR: who built it, lead time, size, findings and how they were judged, disputes, fix rounds, CI first pass, escaped defects, human catches, tokens per role, per step and per AC, and rework tokens. | [spec 002 AC32](../../specs/002-harness-v1.md#acceptance-criteria) | built |
| MET-3 | The metrics run fails with a clear message, leaving the old file in place, when GitHub access is missing, refused or rate limited, or a PR is marked as both AI- and hand-built. | [spec 002 AC33](../../specs/002-harness-v1.md#acceptance-criteria) | built |
| MET-4 | The metrics run lists kinds of finding seen on 3 or more PRs, for the monthly clean-up. | [spec 002 AC34](../../specs/002-harness-v1.md#acceptance-criteria) | built |
| MET-5 | Every team run also records the model provider, the models used, the exact command (without the folders on the computer that ran it) and prompt, and its start and end times; every provider records the same fields. | [spec 002 AC43](../../specs/002-harness-v1.md#acceptance-criteria) | built |
| MET-6 | Every team run keeps its full transcript, secrets masked, for at least 90 days; the run record says where it is; it is never posted as a PR comment. | [spec 002 AC44](../../specs/002-harness-v1.md#acceptance-criteria) | built |
| MET-7 | One read-only command exports run records and findings, with the owner's judgements, as JSON Lines for evals and dashboards. | [spec 002 AC45](../../specs/002-harness-v1.md#acceptance-criteria) | built |
| MET-8 | A run on GitHub keeps its masked transcript for 90 days only when the project's repository is private; in a public repository none is kept and the run record says so and why. Narrows MET-6 for GitHub runs. | [spec 004 AC18](../../specs/004-review-on-github.md#acceptance-criteria) | built |
| MET-9 | A project gets a weekly metrics run from one small caller file, and the owner can start it by hand, with or without a start date. | [spec 010 AC1, AC2](../../specs/010-weekly-metrics-on-github.md#acceptance-criteria) | built |
| MET-10 | Each run writes the metrics file and the export for this project only; a run with a start date keeps them with the run and leaves the kept files alone. | [spec 010 AC3](../../specs/010-weekly-metrics-on-github.md#acceptance-criteria) | built |
| MET-11 | The files are kept on a metrics-only branch, one commit per run that changes them, so earlier weeks stay readable; no weekly PR. | [spec 010 AC4, AC6](../../specs/010-weekly-metrics-on-github.md#acceptance-criteria) | built |
| MET-12 | No team member can change the metrics files or their history; the owner can. | [spec 010 AC5](../../specs/010-weekly-metrics-on-github.md#acceptance-criteria) | built |
| MET-13 | The run's summary lists finding kinds seen on 3 or more PRs and the number of PRs read; a period with no PRs gives empty files and says so. | [spec 010 AC7, AC9](../../specs/010-weekly-metrics-on-github.md#acceptance-criteria) | built |
| MET-14 | A failed run says why and leaves the last good files as they were. | [spec 010 AC8](../../specs/010-weekly-metrics-on-github.md#acceptance-criteria) | built |
| MET-15 | The run uses no Claude model and only one secret, a write key that only runs on the default branch can use; it runs the harness version the project pins. | [spec 010 AC10, AC11](../../specs/010-weekly-metrics-on-github.md#acceptance-criteria) | built |
| MET-16 | A run record's time is the whole run from start to end, and its turns count every turn, including turns after background work such as helpers finished. | [spec 032 AC7](../../specs/032-refused-report-stays-readable.md#acceptance-criteria) | built |
| MET-17 | Every team run record names who ran the step: the owner's GitHub sign-in on their computer, the person who started the workflow on GitHub, or `automatic` when no person did. | [spec 034 AC1 to AC3](../../specs/034-every-run-records-who-ran-it.md#acceptance-criteria) | built |
| MET-19 | The weekly file shows who ran each step of a PR and how many runs have no known tokens or cost; a record from before this shows "unknown". The record holds only the GitHub login. | [spec 034 AC4, AC9, AC10](../../specs/034-every-run-records-who-ran-it.md#acceptance-criteria) | built |
| MET-20 | Every finding names its root step (spec, design, plan, tests, code or unknown), named by whoever raised it; older findings read as unknown. | [spec 038 AC1, AC2, AC7](../../specs/038-each-finding-names-its-root-step.md#acceptance-criteria) | built |
| MET-21 | An approver corrects a root step with `/root <id> <step>`; anyone else's command, or a wrong one, changes nothing and gets a reply. | [spec 038 AC3 to AC6](../../specs/038-each-finding-names-its-root-step.md#acceptance-criteria) | built |
| MET-22 | The weekly metrics count findings per root step, leaving out dismissed ones, and the export says who set each. | [spec 038 AC8, AC9](../../specs/038-each-finding-names-its-root-step.md#acceptance-criteria) | built |
| MET-23 | The issue and spec steps record how many questions each asked about an issue, as one round per step; not recorded is unknown, never 0. | [spec 039 AC1 to AC6](../../specs/039-count-the-questions-before-building.md#acceptance-criteria) | built |
| MET-24 | The weekly metrics and the export show the question counts next to the fix rounds. | [spec 039 AC7, AC8](../../specs/039-count-the-questions-before-building.md#acceptance-criteria) | built |
| MET-26 | The issue interview in the owner's terminal leaves a run record on each of its own issues only, never on an issue another run opened, with tokens and cost as in MET-27; with no issue created, or no own issue it can tell, nothing is posted and the terminal says which and why; neither that nor a record that cannot be posted changes the interview's result. | [spec 034 AC5 to AC8](../../specs/034-every-run-records-who-ran-it.md#acceptance-criteria), [spec 044 AC1, AC2, AC4, AC5, AC7](../../specs/044-interview-counts-only-its-own-issues.md#acceptance-criteria) | built |
| MET-27 | The terminal interview's record holds its tokens and estimated cost, or says unknown, never 0, and names the models used. The weekly file adds them to the merged PR that closes the issue, without the interview's time. An interview on an issue no PR closes, or with no own issue it can tell, is not in the weekly file. An interview with several own issues is counted once, on the lowest-numbered one; when some may be unknown to it, on the lowest-numbered one it knows, and the terminal says an issue may be without a record. | [spec 042 AC1 to AC11](../../specs/042-count-the-interviews-tokens-and-cost.md#acceptance-criteria), [spec 044 AC3, AC6, AC8 to AC10](../../specs/044-interview-counts-only-its-own-issues.md#acceptance-criteria) | built |
| MET-28 | At the end of the terminal interview, one line names the issues that got a run record and the one that holds the tokens and cost, or says that none holds them. | [spec 044 AC11, AC12](../../specs/044-interview-counts-only-its-own-issues.md#acceptance-criteria) | built |
| MET-29 | Every team run records who ran, which step and round, which harness version, turns, time, tokens and estimated cost. A terminal interview is the exception as MET-26 says. | [spec 002 AC31](../../specs/002-harness-v1.md#acceptance-criteria), [spec 044 AC4](../../specs/044-interview-counts-only-its-own-issues.md#acceptance-criteria) | built |
| MET-30 | A finding's root step is the earliest step that could have prevented it, with the line of the spec or plan when it is one of those; without the line it is recorded as unknown. Changes MET-20. | [spec 048 AC7, AC8](../../specs/048-the-engineer-checks-a-change-before-it-is-reviewed.md#acceptance-criteria) | built |
| MET-31 | A run record shows its time, turns and estimated cost on one visible line, such as `42 s, 16 turns, estimated cost $0.26`, the same on GitHub and on the owner's computer, including for a run that did not finish. | [spec 050 AC1 to AC5, AC8, AC9](../../specs/050-run-record-shows-time-turns-and-cost.md#acceptance-criteria) | planned |
| MET-32 | A figure that is not known or is zero is left out of the line, and with none known there is no line. A terminal interview's line has no turns, and its cost only on the record that holds it. | [spec 050 AC6, AC7, AC10](../../specs/050-run-record-shows-time-turns-and-cost.md#acceptance-criteria) | planned |
| MET-33 | The line changes nothing in the hidden part of a run record, and everything that reads run records reads them with or without it. An earlier version does not read records with the line, and the release notes say so for an owner going back. | [spec 050 AC11 to AC13](../../specs/050-run-record-shows-time-turns-and-cost.md#acceptance-criteria) | planned |

## History

| Id | Former wording | Source | Replaced by | When |
|---|---|---|---|---|
| MET-1 | Every team run records who ran, which step and round, which harness version, turns, time, tokens and estimated cost. | [spec 002 AC31](../../specs/002-harness-v1.md#acceptance-criteria) | MET-29 | spec 044 |
| MET-18 | The issue interview in the owner's terminal leaves a run record on each issue it created, with tokens and cost as in MET-25; with no issue created nothing is posted and the terminal says so; a record that cannot be posted never changes the interview's result. | [spec 034 AC5 to AC8](../../specs/034-every-run-records-who-ran-it.md#acceptance-criteria) | MET-26 | spec 044 |
| MET-25 | The terminal interview's record holds its tokens and estimated cost, or says unknown, never 0, and names the models used. The weekly file adds them to the merged PR that closes the issue, without the interview's time. An interview on an issue no PR closes is not in the weekly file. An interview with several issues is counted once, on the lowest-numbered one. | [spec 042 AC1 to AC11](../../specs/042-count-the-interviews-tokens-and-cost.md#acceptance-criteria) | MET-27 | spec 044 |
