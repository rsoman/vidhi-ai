# Plan 009: Design from the approved spec and the design system, then a design gate, technical design

Technical plan for `specs/009-design-stage.md` (issues #23 and #17). The spec says what and why;
this plan says how. Tests are tagged `spec009_ACn`. No new dependency and no new decision record:
it extends the gates (`services/gates.py`), the project settings (`core/project.py`) and the design
skill and rule.

This plan is a change record. The current design lives in `docs/system/`.

## Delivery in two PRs

Both build on the same label reading, so the label comes first.

- **PR A (issue #23): AC1 to AC7.** The `screens` label, the design step's gates, the design
  system setting, and the designer's behaviour with and without a design system.
- **PR B (issue #17): AC8 to AC13.** The design gate before tests, and the pin.

Each PR keeps `docs/product/` and `docs/system/` current and moves its DES rows to built.

## Contract

### The `screens` label (AC1, AC2, AC4, AC11, AC13)

A spec PR "changes screens" when both hold when a step starts:

1. the PR carries the label `screens` (constant `SCREENS_LABEL`, next to the other labels);
2. the latest `labeled` event for `screens` was made by an approver.

The second rule is read from the issue events list (`label_events`). If the label is present but
the last person to apply it is not an approver (the agent App, or anyone else), the label is
ignored and the refusal says `ignored the screens label applied by <login>`. Removing the label
and putting it back counts as a new application, so the last `labeled` event decides. A spec with
no label is a spec without screens: no design, straight to tests (AC13).

Known limit: a label applied by Claude running in an approver's own session carries the approver's
login and no footer, so it cannot be told apart. The approver sees the label on the PR and in its
history (AC2); the tool guard blocks the owner commands for every role, but not label edits. Not
changed here.

### The design step's gates (AC3, AC4)

`design` gets two gates in `GATES`, checked in this order:

1. `_spec_approved` (the existing gate, reused): an approver's own `/approve-spec`, with ignored
   approvals named. Refusal text is unchanged.
2. `_changes_screens`: refuses with "PR N does not change screens: an approver must put the
   `screens` label on it" (or the ignored-label text above).

### The design system setting (AC5, AC7)

New optional table in `.harness/project.toml`:

```toml
[design]
# Where the design system lives: tokens, components, patterns and the visual-language record.
# Files or folders, relative to the repository root.
system = ["docs/design/"]
```

- Absent table or empty list: the project has no design system (AC7).
- A named path that does not exist counts as "cannot be found" (AC7). `harness-doctor` does not report it: a failing doctor would turn CI red for a
  project that names a system the designer is about to propose.
- Names are checked as paths inside the repository (no `..`, not absolute), like the other path
  lists.
- The designer role may write under these paths, so an approved addition (AC6) or a first minimal
  system (AC7) lands as a reviewed file on the spec PR. `roles.designer.write` stays as the
  project sets it; the design paths are added to it when the project loads.

### The designer (AC5, AC6, AC7)

These are agent instructions, not code, so they are checked by review and by one test that the
skill and rule files name each behaviour:

- Skill step 2 reads, in order: the spec and ACs, the paths in `[design] system`, and the existing
  screens the spec touches (found from the spec and the code, read only).
- If there is no system or a path is missing: say so in the first line of the PR comment, propose a
  minimal one (colours, type, spacing, the few components the spec needs) in that comment and write
  nothing in the screens until the owner approves it. Never invent a token inside a screen.
- If a screen needs something the system lacks: propose the addition in a separate comment and wait
  for the owner's reply before any screen uses it.
- The existing rule "a new token needs a change to the visual-language record first" stays.

How "approved" is read: an approver's reply on the proposal comment, which the designer sees when
it runs again (revision rounds have no limit). It is not a command and not a gate: the designs live
in the canvas, so nothing mechanical could check it (see Questions).

### The design gate (PR B: AC8 to AC12)

A design version is a designer run record comment (`step=design`, trusted account), identified by
its comment id and link. For a spec that changes screens, the `tests` step gets a third gate,
`_design_approved`, after `_spec_approved`:

| Situation | Result |
|---|---|
| no design run record yet | refuse: "No design has been posted yet" (AC11) |
| no approver `/approve-design` after the latest design record | refuse: "Waiting for an approver's `/approve-design` on the latest design" (AC8, AC10) |
| `/approve-design` only from a non-approver, the agent App, or with a Claude footer | refuse, each named as ignored with its reason (AC9) |
| an approver's own `/approve-design` comes after the latest design record | pass |
| `/approve-design` before any design exists, or on a spec without the label | counts for nothing; the step that reads it replies once (below) (AC11) |

"After" means a higher comment id, which GitHub assigns in order, so a revised design posted after
an approval closes the gate again without comparing clocks (AC10).

The reply for an approval that counts for nothing is posted by `harness-step` (not by the gate, as
gates only read, apart from the fix round cap): at the start of a `design` or `tests` run it posts
one comment per such approval, answering with the reason, and does not repeat it (it checks for
its own earlier reply by the approval's comment id in a marker).

### The pin (AC12)

When the design gate first passes, `harness-step` posts one comment on the PR, from the agent
account, whole and exact:

```
Design approved: <link to the design record comment>, approved in <link to /approve-design>.
<!-- harness-design-pin v1 <project> design=<comment id> approval=<comment id> -->
```

It is posted once per approved version (it checks for a pin with the same two ids). The engineer,
QA and later readers read the latest pin. This follows the same trusted-comment pattern as the run
records (`read_markers`, whole comments from trusted accounts only).

The spec says "the spec records" the version. A pin comment on the spec PR does that without a
step that writes into `specs/`, which no role does after approval (see Questions).

## Changes

PR A:

- `core/constants.py`: `SCREENS_LABEL = "screens"`.
- `core/github.py`: `label_events` moves from `ReviewGitHub` up to `GitHub`, since the gates now
  read it. `GitHubClient` and the test fake already have it; no other implementer.
- `core/screens.py` (new, pure): `changes_screens(labels, events, approvers) -> ScreensCheck`
  (`yes`, and the ignored reason when the label was applied by a non-approver).
- `core/project.py`: `Project.design_system: tuple[str, ...]`, loaded from `[design] system`;
  designer write areas include them.
- `services/gates.py`: `_changes_screens`, and `"design": (_spec_approved, _changes_screens)` in
  `GATES`.
- `core/design_system.py` (new, pure): reads and checks the `[design] system` paths, so
  `core/project.py` stays under the file size limit.
- `skills/design/SKILL.md`, `rules/roles/designer.md`: the behaviour above.
- `project-template/.harness/project.toml`: the `[design]` table, commented.
- Docs: `docs/product/design.md` (DES-4 to DES-7 built), `docs/system/technical-design.md` (the
  label, the design step's gates, the setting), `docs/system/architecture.md` (the new module),
  `docs/setup-guide.md` (the setting), spec status, changelog.

PR B:

- `core/design_gate.py` (new, pure): find the latest design record, the approvals after it, the
  ignored ones with reasons, the pin comment text and its reader.
- `services/gates.py`: `_design_approved`, and `"tests": (_spec_approved, _design_approved)`,
  which passes at once for a spec without the label (AC13).
- `services/run_step.py`: the replies to approvals that count for nothing, and the pin comment.
- `core/commands.py`: `APPROVE_DESIGN` meaning changes from "Reserved" to "Passes the design gate,
  so the tests step may start for a spec that changes screens (the gates)."
- Docs: DES-8 to DES-10 built, technical design (the gate, the pin; delete "not built yet"),
  architecture if a module is added, spec status, changelog.

## Added while building PR B

- **Stricter label rule** (owner, 2026-12-16, spec AC1): if an approver applied the label and
  someone else later removed or re-applied it, the design and tests steps refuse.
- **Pin link:** the run record shows no screens, so the design skill marks its screens comment
  (`harness-design`) and the pin links it, else the run record.
- **Modules:** `core/design_gate.py` (the rule and pin text) and `services/design_comments.py` (the
  replies and the pin); `run_step` calls them around the gates.
- A design run of any outcome closes an earlier approval; only a finished run is a version.

## Checks

- C1 (AC1): an approver's `screens` label counts; the same label applied by the agent App does not,
  and the refusal names its login. Applied by an approver, removed, applied by the App: ignored.
- C2 (AC2): the label added after `/approve-spec` is read at the next step start; removed, the
  design step refuses again.
- C3 (AC3): `harness-step design` refuses with no `/approve-spec`, names an App approval as
  ignored, passes with an approver's own; with no approver named, names the variable to set.
- C4 (AC4): the label missing refuses design and says so.
- C5 (AC5, AC6, AC7): the skill and rule files each name: read the system and existing screens,
  propose additions separately, say so and propose a minimal system when none or not found, never
  invent a token. The setting loads, rejects `..` and absolute paths, and an absent table means
  no system.
- C6 (AC8, AC9, AC10, AC11, PR B): the table above, one scenario per row, plus a revised design
  after an approval closes the gate.
- C7 (AC12, PR B): the pin names both comments; a second tests run does not post a second pin; a
  new approved version posts a new one.
- C8 (AC13, PR B): no label, tests start on `/approve-spec` alone.

## Questions for the owner

1. **Two PRs or one?** Recommended: two, as above, so #23 ships alone and #17 follows.
2. **Pin as a comment.** The spec says "the spec records" the approved version. Recommended: a pin
   comment on the spec PR, because no role writes into `specs/` after approval. The alternative is
   a small step that edits the spec, which adds a step and a role permission.
3. **Approving a design system proposal.** Recommended: an approver's reply on the proposal, read
   by the designer's next run, with the designer allowed to write the design system files. The
   alternative is a new command such as `/approve-design-system`, which adds a gate for something
   that happens inside the design step.
4. **The setting's name and shape.** Recommended: `[design] system = [paths]`. A single path is
   simpler, but a system is often tokens, components and the visual-language record in separate
   places.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.
