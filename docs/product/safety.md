# Safety and control

What the team may and may not touch, who passes gates, and how the owner stays in control.

## Current criteria

| Id | Criterion | Source | Status |
|---|---|---|---|
| SAFE-1 | Each project names its own protected areas, owner-only areas and test folders. | spec 001 AC11 | planned |
| SAFE-2 | The harness always protects its own settings, the project's harness settings and the project's workflows from the team, whatever the project's settings say. A project can add protected areas but cannot remove these. | spec 001 AC12 | planned |
| SAFE-3 | A gate passes only on a comment from a person the project names as an approver. Agent runs post under the team's own identity, so nothing they post can count as an approval. | spec 001 AC13 | planned |
| SAFE-4 | When the project names no approver, no gate passes and the harness says what to set. | spec 001 AC14 | planned |
| SAFE-5 | A project can name more than one approver without any change to the harness. | spec 001 AC15 | planned |
| SAFE-6 | Only the owner can pass a gate or merge: gate commands from anyone else are ignored, and no team member can merge. | spec 002 AC24 | planned |
| SAFE-7 | The owner can run any single step, or run all steps up to the next gate, which says what the owner needs to do. Closed PRs and refused issues run nothing. | spec 002 AC27 | planned |
| SAFE-8 | A command naming an unknown finding changes nothing and replies with the open ones. | spec 002 AC28 | planned |
| SAFE-9 | Each team member can change only its own area. No team member can change the harness, its settings or the project rules. When in doubt the harness blocks. | spec 002 AC29 | planned |
| SAFE-10 | (v1.1) The pipeline starts when the owner labels an issue ready, runs one feature at a time, and can be switched off with one setting. | spec 002 AC30 | planned |

## History

None yet.
