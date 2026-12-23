# NNN: Feature name

- **Status:** draft | approved | done
- **Owner:** Claude-generated | hand-written
- **Technical plan:** `docs/plans/NNN-name.md` (written by the engineer after the ACs are approved)
- **Plan review:** needed | not needed (the owner approves this with the ACs; left out, a plan review is needed)

Functional, in the product owner's voice: what and why, not how. No code, file or library names
unless the owner asks for one (vidhi writing rule).

## Goal

One or two sentences: what the user can do after this ships, and why it matters.

## Out of scope

What this spec deliberately does not cover.

## Journeys

Numbered steps of what the user does and sees.

## Assumptions

Small assumptions the owner confirms at the AC gate. May be empty.

## Acceptance criteria

Numbered `AC1`, `AC2`... as plain sentences, each naming its source (issue line, ADR or design
record, answered question). Cover positive, negative (bad input, no auth, another user's data,
upstream failure) and edge cases (empty, longest, boundaries, repeats). The owner approves these in
a spec-only PR; the engineer writes the Gherkin scenarios from them. A criterion that only review can check (for
example wording in a guide) says `Not testable by a scenario: <reason>` in its text; it is then listed
as excluded instead of needing a scenario.

- **AC1** ...

## Decisions

Links to ADRs (`docs/adr/`), design records (`docs/design/`) and owner decisions this spec depends on.

## Proof

One row per criterion: how a tester causes the case, and what is then seen, with the exact text of any
message. A message says what failed and what the owner does next. For a criterion that is not testable
by a scenario, say how a reader checks it. Write a bar inside a cell as `\|`.

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | ... | ... |
