# Project isolation

Each project keeps its own secrets, identity and data.

## Users

The project owner, who approves at the gates and merges; later, other approvers the project names.

## Journeys

- **Adopt.** The owner adds a few small files to the project: which harness version to use, the project's settings and the workflows that call the harness. No harness code is copied. The next session in that project has the team's commands. ([spec 001 journey 1](../../specs/001-adopt-the-harness.md#journeys))

## Current criteria

| Id | Criterion | Source | Status |
|---|---|---|---|
| ISO-1 | Each project keeps its own secrets, team identity install, approvers, findings records, run records and metrics. The harness never reads or writes one project's data in another. | [spec 001 AC16](../../specs/001-adopt-the-harness.md#acceptance-criteria) | planned |
| ISO-2 | In GitHub, two projects on different harness versions each run their own version. | [spec 001 AC17](../../specs/001-adopt-the-harness.md#acceptance-criteria) | planned |
| ISO-3 | Each project keeps its own settings and metrics; the harness never mixes data from two projects and stops clearly when a project's settings are missing. | [spec 002 AC35](../../specs/002-harness-v1.md#acceptance-criteria) | planned |

## History

None yet.
