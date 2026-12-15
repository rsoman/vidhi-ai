---
name: fix
description: Fix accepted and upheld findings, one round. Usage /vidhi:fix <pr>.
disable-model-invocation: true
---

Spec 002 AC20, AC21, spec 006 AC15. `harness-step` enforces the two-round cap, the owner's
permission for each extra round, and that no fix round starts while a dispute is open.

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show
   engineer --step`. If it fails, stop and report its message: this step runs only inside
   `harness-step`, which sets the role and the guard. Then read
   `${CLAUDE_PLUGIN_ROOT}/agents/engineer.md` and act as the engineer.
2. `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-ledger show <pr>`; fix findings with status
   `accepted` or `upheld`.
3. A bug finding: first a test that fails before the fix, then the fix. Resolve it with `uvx --from
   "${CLAUDE_PLUGIN_ROOT}" harness-ledger move <pr> <id> resolved --fix <sha> --test <path>`; the
   harness runs the test on both commits.
4. Update `docs/system/` pages if the fix changes them. Commit `Fix R1: <what>`, push.
