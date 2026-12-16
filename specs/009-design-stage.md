# 009: Design from the approved spec and the project's design system, then a design gate

- **Status:** approved (AC1 to AC7 built, plan 009; AC8 to AC13 next)
- **Owner:** Claude-generated
- **Phase:** v0.2.0 (milestone 1 on GitHub: everything before Vaikhari moves onto the harness)
- **Technical plan:** `docs/plans/009-design-stage.md` 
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

1. **Mark it.** An approver puts the `screens` label on the spec PR when the spec changes screens.
   The owner sees the label when approving the ACs and can add or remove it.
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

- **AC1** **Owner decision (answered: a label).** A spec changes screens when its PR carries the
  `screens` label, and only a label an approver applied counts. A label applied by anyone else, the
  agent App included, is ignored and named as ignored. Only a spec that changes screens goes through
  design and the design gate. If an approver applied the label and someone who is not an approver
  later removed it or applied it again, the design and test steps refuse and name who changed it,
  until an approver applies or removes it again. (issue #17: "how a spec says changes screens needs
  a decision"; owner, 2026-12-16: nobody but an approver may switch the design gate off)
- **AC2** The label is read when the step starts. If it is added or removed after the ACs are
  approved, the design and test steps act on the label as it is then, and the owner sees the change
  in the PR's history. (edge case: never guess)

### Design starts after the ACs are approved

- **AC3** The design step refuses a spec until an approver has approved its ACs, and the refusal
  says what is missing. Approvals from anyone else, the agent App included, do not count and
  are named as ignored. (issue #23 scope 1, spec 002 AC8)
- **AC4** The design step refuses a spec without the `screens` label, and says so. (edge case)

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
- **AC9** `/approve-design` from anyone who is not an approver, from the agent App, or written
  by Claude in an approver's session does not count; the refusal names it as ignored. (issue #17,
  spec 001 AC13, spec 002 AC24)
- **AC10** An approval counts for the latest design posted before it. When the designer posts a
  revised design after an approval, the gate is closed again until the owner approves the new
  version. (edge case, spec 002 AC7: revisions have no round limit)
- **AC11** `/approve-design` posted before any design exists, or on a spec without the `screens` label,
  counts for nothing and gets a reply saying why. (edge case)
- **AC12** Once the design is approved, a comment on the spec PR records which version was
  approved, with a link, so the engineer, QA and later readers build and check against that version.
  (spec 002 AC6: "the approved version is pinned in the spec"; owner, 2026-12-16: the pin is a
  comment on the spec PR, because no role writes into the spec after it is approved)
- **AC13** A spec without the `screens` label, where AC1 does not refuse it, goes from approved ACs straight to tests, as today.
  (spec 002 AC6)

## Decisions

- ADR 0002: designs stay in the claude.ai canvas; separate design gate; visual-language record
  approved first; no round cap (owner, 2026-12-05 and 2026-12-06).
- Issues #23 and #17 are one spec because they share the "changes screens" decision and one journey
  (approved ACs, design, design approval). Say if you want them split.
- **AC1 decided (owner, 2026-12-16): a PR label.** A label can be changed by anyone who can label,
  the agent App included, and nobody approves it. To keep the gate safe, AC1 counts only a label an
  approver applied (GitHub records who applied it). If you would rather any label counted, say so
  and AC1 is reworded.
