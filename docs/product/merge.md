# Walkthrough and merge

Every change explained before the owner merges.

## Users

The project owner, who approves at the gates and merges; later, other approvers the project names.

## Journeys

- **Merge.** The owner reads a walkthrough of the change, functional and technical, mapped to the ACs, and merges. Nobody else can merge. ([spec 002 journey 6](../../specs/002-harness-v1.md#journeys))

## Current criteria

| Id | Criterion | Source | Status |
|---|---|---|---|
| MERGE-1 | Every AI-built PR gets a walkthrough of every changed file, functional and technical, mapped to the ACs, with a copy in the owner's learning folder. A PR cannot be marked ready unless the walkthrough matches its latest code. | [spec 002 AC23](../../specs/002-harness-v1.md#acceptance-criteria) | built |
| MERGE-2 | A finished PR is ready to merge without a walkthrough; the message says that `/walkthrough` asks for one. Replaces MERGE-1. | [spec 054 AC1, AC2](../../specs/054-the-walkthrough-is-optional.md#acceptance-criteria) | planned |
| MERGE-3 | An approver's `/walkthrough` on an open PR of the team explains its latest commit at any point and changes nothing about where the work is; one that cannot start or does not finish is answered with the reason. | [spec 054 AC3 to AC7](../../specs/054-the-walkthrough-is-optional.md#acceptance-criteria) | planned |
| MERGE-4 | Setup asks for no walkthrough check, and the health check says how to remove an old one. | [spec 054 AC8, AC9](../../specs/054-the-walkthrough-is-optional.md#acceptance-criteria) | planned |

## History

None yet.
