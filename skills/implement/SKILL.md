---
name: implement
description: Make the frozen failing tests pass, test by test, in commits that name their ACs. Usage /vidhi:implement <pr>.
disable-model-invocation: true
---

Spec 002 AC12, AC13. `harness-step` has already checked that no blocking `T` finding is open.

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show
   engineer --step`. If it fails, stop and report its message: this step runs only inside
   `harness-step`, which sets the role and the guard. Then read
   `${CLAUDE_PLUGIN_ROOT}/agents/engineer.md` and act as the engineer.
2. Read the spec, the approved plan and the frozen tests. Run the failing tests. When the plan
   must change, update the plan in this PR and say why in the PR body (spec 012 AC14).
3. Make one pass with the smallest change; add unit tests for internal logic as you go (new tests
   are fine; frozen ones may not change); refactor while green. Repeat.
4. Commit per AC or small group: `Implement AC4-AC6: <what>`.
5. A frozen test looks wrong? Post a test dispute (which test, why, the proposed change), stop.
6. Update the `docs/system/` pages the plan names. A bug PR tied to a page criterion marked not
   yet working: change that row's status on its product page to `built` in this PR, so the page is
   right when the fix merges. The engineer's areas do not include `docs/product/` unless the
   project added it; when the guard blocks the write, name the row and its new status in the PR body
   instead, so it is changed before merge. Run the project's checks and 80% changed-lines
   coverage. Fill in the PR template.
7. Over about 400 changed lines with no reason given: post a proposed stacked split, do not mark
   ready. Otherwise push and mark the PR ready with `uvx --from "${CLAUDE_PLUGIN_ROOT}"
   harness-ledger ready <pr>`; it refuses while a dispute is open, then report that and stop.
