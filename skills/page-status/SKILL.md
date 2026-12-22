---
name: page-status
description: After review and QA of a bug fix, mark the product page criterion the bug broke as built. Usage /vidhi:page-status <pr>.
disable-model-invocation: true
---

Spec 041 AC10. `harness-step` runs this once on a bug PR whose review and QA are clean.

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show
   product-owner --step`. If it fails, stop and report its message: this step runs only inside
   `harness-step`, which sets the role and the guard. Then read
   `${CLAUDE_PLUGIN_ROOT}/agents/product-owner.md` and act as the product-owner.
2. Read the bug PR, its bug issue and the triage comment. Find the page criterion id it names, if
   any. A bug tied only to a spec AC has no page criterion: change nothing, make no commit, say so
   in one comment, and stop.
3. Find that criterion's row on its product page. When its status is `not yet working (bug
   #<issue>)` and QA signed the fix off, change only the status to `built`. Change no other word
   of the row or the page.
4. Commit `Page: <id> built` on the PR's branch, push, and comment which row changed. Do not touch
   code, specs or tests, and do not mark the PR ready.
