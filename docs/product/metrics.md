# Metrics

Every run measured, and a weekly file to improve the team.

## Users

The project owner, who approves at the gates and merges; later, other approvers the project names.

## Journeys

- **Improve the team.** Weekly, the owner runs one command and gets a metrics file: how each PR went, what it cost in tokens, and how much was rework. ([spec 002 journey 9](../../specs/002-harness-v1.md#journeys))

## Current criteria

| Id | Criterion | Source | Status |
|---|---|---|---|
| MET-1 | Every team run records who ran, which step and round, which harness version, turns, time, tokens and estimated cost. | [spec 002 AC31](../../specs/002-harness-v1.md#acceptance-criteria) | planned |
| MET-2 | The weekly metrics file has one row per PR: who built it, lead time, size, findings and how they were judged, disputes, fix rounds, CI first pass, escaped defects, human catches, tokens per role, per step and per AC, and rework tokens. | [spec 002 AC32](../../specs/002-harness-v1.md#acceptance-criteria) | planned |
| MET-3 | The metrics run fails with a clear message, leaving the old file in place, when GitHub access is missing, refused or rate limited, or a PR is marked as both AI- and hand-built. | [spec 002 AC33](../../specs/002-harness-v1.md#acceptance-criteria) | planned |
| MET-4 | The metrics run lists kinds of finding seen on 3 or more PRs, for the monthly clean-up. | [spec 002 AC34](../../specs/002-harness-v1.md#acceptance-criteria) | planned |

## History

None yet.
