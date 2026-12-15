# 009: Design from the approved spec and the project's design system, then a design gate

- **Status:** draft (awaiting the owner's approval of the ACs)
- **Owner:** Claude-generated
- **Phase:** v0.2.0 (milestone 1 on GitHub: everything before Vaikhari adopts the harness)
- **Technical plan:** `docs/plans/009-design-stage.md` (written after the ACs are approved)
- **Source:** issues #23 and #17, spec 002 AC6 to AC8, ADR 0002.

## Goal

For a spec that changes screens, the designer starts only after the owner has approved the
acceptance criteria, designs with the project's own design system and the screens that already
exist, and the engineer cannot start the tests until the owner has approved the design. Screens
then match what the owner approved and what the product already looks like.

## Who it is for

- **The owner**, who approves the ACs, then the screens, before anything is built.
- **The designer and the engineer**, who need one clear signal for when each may start.

## Out of scope

- How the designs are drawn and where: they stay in the claude.ai design canvas (ADR 0002), as
  spec 002 AC6 says.
- Checking built screens against the design (spec 002 AC37, a later release).
- Screen changes made by a bug fix (spec 002 AC25, AC26). A bug that needs a new screen is a missing
  requirement and goes back to the spec.
- A spec whose ACs change after they were approved. Today that needs a new approval of the spec;
  this spec does not change that.

## Journeys

1. **Mark it.** When writing a spec, the product owner states whether it changes screens. The owner
   sees that statement when approving the ACs and can correct it.
2. **Design after approval.** Once the ACs are approved, the designer reads the spec, the project's
   design system and the existing screens the spec touches, and draws every state. Before the ACs
   are approved, the design step refuses and says why.
3. **No design system yet.** In a project that names none, the designer says so and proposes a small
   one (colours, type, spacing, the few components the spec needs) for the owner to approve first.
   Only then does it draw the screens.
4. **Approve the design.** The owner comments on the designs until satisfied, then comments
   `/approve-design` on the spec PR. The spec records which version was approved. Until then, the
   test step refuses on that spec and says why.

## Assumptions

- The approval is a comment on the spec PR, like `/approve-spec`, and counts only from an approver
  writing as themselves (spec 001 AC13).
- "Design system" means what the designer must reuse: tokens (colours, type, spacing), components,
  patterns, and the visual-language record of spec 002 AC6.

## Acceptance criteria

Sources: issues #23 and #17, spec 002 AC6 to AC8. Questions for the owner are marked **Owner
decision** with the recommended answer written into the AC.

### Which specs need a design

- **AC1** **Owner decision.** Every spec states whether it changes screens. The product owner fills
  it in; the owner approves it with the ACs. Only a spec that says it changes screens goes through
  design and the design gate. (issue #17: "how a spec says changes screens needs a decision")
- **AC2** A spec that does not state it is treated as not ready: the design and test steps refuse
  it and name the missing statement. (edge case: never guess)

### Design starts after the ACs are approved

- **AC3** The design step refuses a spec until an approver has approved its ACs, and the refusal
  says what is missing. Approvals from anyone else, the team's identity included, do not count and
  are named as ignored. (issue #23 scope 1, spec 002 AC8)
- **AC4** The design step refuses a spec that says it changes no screens, and says so. (edge case)

### The design system

- **AC5** A project can name where its design system lives. The designer reads it and the existing
  screens the spec touches before drawing, and uses only the tokens, components and patterns it
  holds. (issue #23 scope 2, spec 002 AC6)
- **AC6** When a design needs something the design system does not have, the designer proposes the
  addition separately and the owner approves it before any screen uses it. (designer rule, spec 002
  AC6)
- **AC7** In a project that names no design system, or names one that cannot be found, the designer
  says so and proposes a minimal one for the owner to approve first. It never invents tokens inside a
  screen design. (issue #23 scope 3)

### The design gate

- **AC8** For a spec that changes screens, the test step refuses until an approver has commented
  `/approve-design` on the spec PR. The refusal says the design is not approved yet. (issue #17,
  spec 002 AC8)
- **AC9** `/approve-design` from anyone who is not an approver, from the team's identity, or written
  by Claude in an approver's session does not count; the refusal names it as ignored. (issue #17,
  spec 001 AC13, spec 002 AC24)
- **AC10** An approval counts for the latest design posted before it. When the designer posts a
  revised design after an approval, the gate is closed again until the owner approves the new
  version. (edge case, spec 002 AC7: revisions have no round limit)
- **AC11** `/approve-design` posted before any design exists, or on a spec that changes no screens,
  counts for nothing and gets a reply saying why. (edge case)
- **AC12** Once the design is approved, the spec records which version was approved, with a link,
  so the engineer, QA and later readers build and check against that version. (spec 002 AC6:
  "the approved version is pinned in the spec")
- **AC13** A spec that changes no screens goes from approved ACs straight to tests, as today.
  (spec 002 AC6)

## Decisions

- ADR 0002: designs stay in the claude.ai canvas; separate design gate; visual-language record
  approved first; no round cap (owner, 2026-12-05 and 2026-12-06).
- Issues #23 and #17 are one spec because they share the "changes screens" decision and one journey
  (approved ACs, design, design approval). Say if you want them split.
- **Owner decision needed on AC1.** Options: (a) a statement in the spec, filled in by the product
  owner and approved with the ACs (recommended, written in); (b) a label on the spec PR; (c) worked
  out from which files the code changes. (a) is approved at gate 1 and visible to every reader. A
  label can be changed by anyone who can label, the team's identity included, and nobody approves
  it. Files are only known after the code exists, which is too late.
