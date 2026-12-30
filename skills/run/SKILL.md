---
name: run
description: Run the pipeline on an issue or PR until the next owner gate, one harness step at a time. For the owner's own session. Usage /vidhi:run <issue or pr>.
disable-model-invocation: true
---

Spec 002 AC27. Run only in the owner's own session, with no team role: each step below starts its
own guarded run through `harness-step`, which sets the role.

If the owner has only a rough line and no issue yet, run nothing: tell them to start the interview
in a terminal with `harness-step issue "<rough line>"` (through the setup guide's shell function,
`vidhi harness-step issue "<rough line>"`). It needs their answers, so it cannot run from here.

1. Read the state: open or closed, labels, the ledger (`uvx --from "${CLAUDE_PLUGIN_ROOT}"
   harness-ledger show <pr>`), run records.
2. Closed or merged PR: run nothing; say why. An issue or PR labelled `ai:needs-human`: the team asked
   something. If the owner has answered in a comment since, take the label off (and `ai:needs-spec`
   from a bug, whose next step is then `bug`) and go on with the step that asked. If not, run nothing
   and show the questions.
3. Issue with no PR: `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-step spec <issue>`. A bug (labelled
   `bug`): `bug`, then `bug-repro`, which opens the PR; then `bug-check`.
4. PR: pick the next step from the pipeline (`spec-review` and `spec-answer` on a spec PR, then
   `plan`, `choice-challenge` when the plan step asked a choice, `plan-challenge`, `tests`, `review-tests`, `triage`, `implement`, `review`, `triage`, `fix`, `qa`, `triage`, `fix`, `page-status`; `qa` waits
   until the review has nothing open; `spec-answer` runs once more for a spec finding that is still
   `accepted`) and run it with `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-step <step> <pr>`. Repeat until a gate.
5. After each step the harness posts "What you do now" on GitHub and prints it, when it is the
   owner's turn. Show that message as it is and stop. Gates stop the run: the spec approval (and the design approval for screens), the plan approval (after the
   lead engineer has read the plan), disputes and
   questions only the owner can decide (the owner rules with `/uphold <id>` or `/dismiss <id>`; the next step applies them), `ai:stuck`
   (one more fix round, take over, or close), and the owner's own merge. Say which gate and what the
   owner should do.
6. Every finding must be fixed, dismissed or put off; only the owner puts one off, with `/defer`.
   Run no walkthrough: the owner asks for one with `/walkthrough` when they want it. Only when no
   finding is open: `uvx --from
   "${CLAUDE_PLUGIN_ROOT}" harness-ledger ready <pr> --label`, which adds `ai:ready-to-merge` and
   refuses while a dispute is open.
