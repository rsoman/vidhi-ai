# Plan 022: The owner's rulings survive a review that does not finish, technical design

Technical plan for `specs/022-rulings-survive-an-unfinished-review.md` (issue #91). The spec says
what and why; this plan says how. Tests are tagged `spec022_ACn`. No new decision record and no new
dependency.

Drafted together with the spec at the owner's request (2026-12-18), ahead of the AC approval. It is
checked again once the ACs are approved, and changed if they change.

This plan is a change record. The current design lives in `docs/system/`.

## Cause

`services/review.py` takes the ledger snapshot (`_ledger_comment`, around line 264) before it calls
`run_step("review", ...)`. `run_step` (`services/run_step.py`, line 123) then applies the owner's
waiting commands through `apply_owner_commands`, which saves the ledger. When the run is unfinished,
`_restore_ledger` writes the old snapshot back, so those commands are undone, while their replies
stay on the PR.

## Contract

The review applies the waiting owner commands itself, before it takes the snapshot. The snapshot is
then the ledger with the owner's decisions in it, and restoring it removes only what the review run
added. `run_step` still calls `apply_owner_commands`; it finds every command already answered (the
reply markers) and changes nothing, so each command is applied once.

## Changes

- `src/vidhi/services/review.py`, step 3 of `review_on_github`: call `apply_owner_commands(context,
  pr=pr)` first; on code 1 stop with its message and no Claude run (the same stop `run_step` makes
  today); then take the ledger snapshot. The docstring's "How" list gains the step.
- The review's GitHub protocol (`ReviewGitHub`) gains whatever methods `apply_owner_commands`
  needs, if it lacks any; no new adapter.
- `docs/product/review-and-findings.md`: REV-45 and REV-46 planned (this PR); marked built with
  the code.

## Checks

- C1 (AC1, AC3): a fake GitHub holds a ledger with R3 disputed and an approver's `/dismiss R3`;
  the Claude run returns an unfinished result; afterwards the ledger has R3 dismissed and one reply.
- C2 (AC2): the same, with the run adding R4; afterwards R4 is not in the ledger.
- C3 (AC4): no waiting command and an unfinished run; the ledger text is identical to before.
- C4 (AC5): the ledger cannot be saved; the review stops before Claude runs and posts nothing.
- C5 (AC6): after C1, the `run_step` call inside the review posts no second reply.

Tests go in `tests/test_rulings.py` (C1, C5) and `tests/test_review_on_github.py` (C2 to C4),
written first and shown failing.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.

## Changes while building

- `run_step` gains a keyword `commands` (default True). The review passes `commands=False`
  instead of letting `run_step` find every command already answered, as the contract above said.
  Why: a ruling posted in the moment between the review applying the waiting commands and
  `run_step` starting would otherwise be applied and answered inside the run, and then undone by
  putting the ledger back, the same bug in a smaller window. With the flag it waits for the next
  step, as spec 006 AC6 says for rulings made while a step runs. A test posts a ruling in that
  moment and checks it is neither applied nor answered, then applied by the next review.
- `apply_owner_commands` now raises a GitHub refusal of the token (401 or 403) while reading,
  instead of turning it into "Owner commands not applied". The review now reads the comments there
  first, and the existing check that a refused token is named as such (spec 004 AC15) would
  otherwise have failed. `run_step` reads the comments before it, so the local step is unchanged.
- A broken ledger comment used to stop the review with an unhandled error (the ledger snapshot
  parsed it first); it now stops with "Owner commands not applied" before Claude, as AC5 asks.
- All checks are in `tests/test_review_on_github.py`, which has the review's fakes; none in
  `tests/test_rulings.py`. Each unfinished case is checked for the time limit, the turn cap and a
  run with no result; AC1 covers `/dismiss`, `/uphold` and `block`.
- `run_step.py` stays under the 300-line limit: the module docstring was reflowed to make room.
