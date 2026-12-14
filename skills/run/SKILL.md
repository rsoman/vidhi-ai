---
name: run
description: Run the pipeline on an issue or PR until the next owner gate, one harness step at a time. For the owner's own session. Usage /vidhi:run <issue or pr>.
disable-model-invocation: true
---

Spec 002 AC27. Run only in the owner's own session, with no team role: each step below starts its
own guarded run through `harness-step`, which sets the role.

1. Read the state: open or closed, labels, the ledger (`uvx --from "${CLAUDE_PLUGIN_ROOT}"
   harness-ledger show <pr>`), run records.
2. Closed or merged PR, or an issue labelled `ai:needs-human`: run nothing; say why.
3. Issue with no PR: `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-step spec <issue>`, or `bug` if
   labelled `bug`.
4. PR: pick the next step from the pipeline (`tests`, `review-tests`, `triage`, `implement`,
   `review`, `qa`, `triage`, `fix`, `walkthrough`) and run it with `uvx --from
   "${CLAUDE_PLUGIN_ROOT}" harness-step <step> <pr>`. Repeat until a gate.
5. Gates stop the run: the spec approval (and the design approval for screens), disputes, `ai:stuck`
   (one more fix round, take over, or close), and the owner's own merge. Say which gate and what the
   owner should do.
6. Label `ai:ready-to-merge` only when no blocking finding or dispute is open and the
   `harness/walkthrough` status is green.
