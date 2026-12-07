# Project isolation

Each project keeps its own secrets, identity and data.

## Current criteria

| Id | Criterion | Source | Status |
|---|---|---|---|
| ISO-1 | Each project keeps its own secrets, team identity install, approvers, findings records, run records and metrics. The harness never reads or writes one project's data in another. | spec 001 AC16 | planned |
| ISO-2 | In GitHub, two projects on different harness versions each run their own version. | spec 001 AC17 | planned |
| ISO-3 | Each project keeps its own settings and metrics; the harness never mixes data from two projects and stops clearly when a project's settings are missing. | spec 002 AC35 | planned |

## History

None yet.
