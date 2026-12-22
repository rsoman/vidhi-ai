# Plan 038: each finding names the step that caused it, technical design

Technical plan for `specs/038-each-finding-names-its-root-step.md` (issue #134). Tests are tagged
`spec038_ACn`. No new dependency and no new decision record: the root step is two more fields on a
finding, and `/root` is one more approver command, read like `/uphold`.

This plan is a change record. The current design lives in `docs/system/`.

## Contract

- A finding has `root_step` (one of `spec`, `design`, `plan`, `tests`, `code`, `unknown`) and
  `root_set_by` (`reviewer` or `approver`). Both have defaults, so a finding saved before this
  change reads as unknown, set by the reviewer, and nothing else about it changes.
- The agent that raises a finding writes `root_step` in the JSON it hands to `harness-ledger add`.
  A missing or unlisted value is saved as `unknown`. `harness-ledger add` always saves
  `root_set_by` as `reviewer`, whatever the agent wrote.
- An approver writes `/root <id> <step>` in a PR comment. The comment is read like a ruling:
  answered once through the reply marker, latest one on a finding wins, and from anyone but an
  approver writing themselves it changes nothing.

## Changes

- `core/root_steps.py` (new): `ROOT_STEPS`, `parse_root(body)` and `RootCommand`.
- `core/commands.py`: the `/root` command in the table, so the tool guard blocks it for every role.
- `core/ledger.py`: the two fields, the check that turns an unlisted step into `unknown`, and
  `Ledger.set_root`, which changes only those two fields, whatever the finding's status.
- `services/root_commands.py` (new): `latest_roots` and `root_reply`, the same shape as the
  ruling's. `services/owner_commands.py`: reads `/root` beside `block` and the rulings, and saves
  `root_set_by` as `reviewer` when findings are added.
- `services/metrics_roots.py` (new): `root_counts`, the findings of a PR per root step without the
  dismissed ones. `services/metrics.py`: six new columns.
- The export needs no code: it writes every ledger field, so the two new ones are in it.
- `skills/review`, `review-tests`, `bug-check`, `qa`, `spec-review`: name the step in each finding.
- Docs: `docs/product/` rows built, `docs/system/technical-design.md`, changelog.

## Checks

- C1 (AC1): the five skills tell the reviewer to name the root step; a finding with one is saved
  with it and shown by `harness-ledger show`.
- C2 (AC2, AC7): no step, an unlisted step and an old finding all read as unknown and are accepted.
- C3 (AC3, AC4, AC5, AC6): `/root` from an approver, from the agent App, from Claude under an
  approver's login, with a wrong id, a wrong step, and twice on one finding.
- C4 (AC8): the metrics columns count each root step and leave out a dismissed finding.
- C5 (AC9): an export line has `root_step` and `root_set_by`, and `root_set_by` turns to
  `approver` after a correction.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.
