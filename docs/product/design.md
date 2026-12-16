# Design

Screens drawn and approved before building, for specs that change screens.

## Users

The project owner, who approves at the gates and merges; later, other approvers the project names.

## Journeys

- **Approve the screens** (screen changes only). The designer draws every state of each screen from the approved visual language. The owner comments on the designs until satisfied, then approves. ([spec 002 journey 3](../../specs/002-harness-v1.md#journeys))
- **Design after approval, with the design system.** An approver marks a spec that changes screens with the `screens` label. The designer starts only after the ACs are approved, works from the project's design system and existing screens (proposing a minimal system first if there is none), and tests wait for `/approve-design`. ([spec 009 journeys](../../specs/009-design-stage.md#journeys))

## Current criteria

| Id | Criterion | Source | Status |
|---|---|---|---|
| DES-1 | For a spec that changes screens, the designer draws the default, loading, empty and error states and every state the ACs name, on mobile and desktop (tablet only where the layout differs), using only the approved visual language. The approved version is pinned in the spec. Specs without screen changes skip this step. | [spec 002 AC6](../../specs/002-harness-v1.md#acceptance-criteria) | planned |
| DES-2 | The owner revises a design by commenting on it; there is no limit on rounds. | [spec 002 AC7](../../specs/002-harness-v1.md#acceptance-criteria) | planned |
| DES-3 | (v1.1) Built screens are checked automatically against the design rules, and against the approved design by QA, with differences reported as findings. | [spec 002 AC37](../../specs/002-harness-v1.md#acceptance-criteria) | planned |
| DES-4 | A spec changes screens when an approver put the `screens` label on its PR; a label from anyone else is ignored and named; the label is read when each step starts. If someone else removes or re-applies an approver's label, the design and test steps refuse until an approver sets it again (planned). | [spec 009 AC1, AC2](../../specs/009-design-stage.md#acceptance-criteria) | built |
| DES-5 | The design step refuses a spec until an approver has approved its ACs, and refuses a spec without the `screens` label. | [spec 009 AC3, AC4](../../specs/009-design-stage.md#acceptance-criteria) | built |
| DES-6 | The designer reads the project's design system and the existing screens the spec touches, uses only what the system holds, and proposes any addition for approval first. | [spec 009 AC5, AC6](../../specs/009-design-stage.md#acceptance-criteria) | built |
| DES-7 | With no design system, or one that cannot be found, the designer proposes a minimal one for approval and never invents tokens inside a screen. | [spec 009 AC7](../../specs/009-design-stage.md#acceptance-criteria) | built |
| DES-8 | For a spec that changes screens, tests wait for an approver's `/approve-design` on the spec PR; approvals from anyone else are named as ignored. | [spec 009 AC8, AC9](../../specs/009-design-stage.md#acceptance-criteria) | planned |
| DES-9 | An approval counts for the latest design before it; a revised design needs a new approval; an approval with no design, or on a spec with no screens, counts for nothing. | [spec 009 AC10, AC11](../../specs/009-design-stage.md#acceptance-criteria) | planned |
| DES-10 | The approved design version is recorded on the spec PR with a link; specs without screen changes go straight to tests. | [spec 009 AC12, AC13](../../specs/009-design-stage.md#acceptance-criteria) | planned |

## History

None yet.
