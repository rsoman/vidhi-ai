---
name: fix
description: Fix accepted and upheld findings, one round. Usage /vidhi:fix <pr>.
disable-model-invocation: true
---

Spec 002 AC20, AC21, spec 006 AC15. `harness-step` enforces the two-round cap, the owner's
permission for each extra round, and that no fix round starts while a dispute is open.

**A gap in the plan.** While building, a choice the plan and spec leave open is a gap when it
changes what a part does or passes on, what is stored, what the owner sees, risks or pays, or adds
a dependency. Do not fill it. Local names, the inside layout of a function and the exact words of a
message the spec does not give are details: decide them and go on. For a gap, commit and push what
does not depend on it, then give one JSON object on standard input to `uvx --from
"${CLAUDE_PLUGIN_ROOT}" harness-github plan-gap <pr>`, and stop. Its fields are "question",
"recommended" (one of the answers), "why", "problem", "example", "choices" (two or more, each with
"answer", "get" and "cost") and "costly" (true for a new technology or a choice only the owner can
make). Never change the spec or the approved plan: the push is refused. When the owner answered a
gap with `/run-next`, decide it yourself and say what you chose in a comment under the heading
"### Decided by the builder".

On GitHub, do every read, search, comment, push, pull request and label with
`uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-github` (`--help` lists its commands), never with `gh` or
`git push`. Longer text goes on standard input.

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show
   engineer --step`. If it fails, stop and report its message: this step runs only inside
   `harness-step`, which sets the role and the guard. Then read
   `${CLAUDE_PLUGIN_ROOT}/agents/engineer.md` and act as the engineer.
2. `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-ledger show <pr>`; fix findings with status
   `accepted` or `upheld`. The harness's comment "Explanations in the code" names places with no
   explanation? Add a one-line docstring to each, also when there is no finding to fix.
3. A frozen test looks wrong? Do not change it: hand it over with `harness-test-dispute`, as step 5
   of `skills/implement/SKILL.md` says.
   A test dispute on the PR that the owner allowed: make the change it names.
   A bug finding: first a test that fails before the fix, then the fix.
4. Update `docs/system/` pages if the fix changes them. Commit `Fix R1: <what>`. Do not push yet.
5. Self-check, before you push. Post one comment:

   ## Self-check

   ### What else uses this

   Each place in the project that uses what you changed, and what you did to make sure it still
   works. Nothing uses it? Say how you looked.

   ### R1

   One heading per finding you fixed, with its id: the other forms of the reviewer's example that you
   tried, and what happened with each. Include harmless forms that the fix must still accept.

   A problem you find is fixed now, with a test, before the push. The step is not finished without
   this comment.
   Then: commit your work, then run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-explanations check <pr>`
   before you push. It names each place with no explanation: add what it names, commit and run it
   again. It reads committed work only, and posts nothing.
6. Push, then resolve each finding you fixed, so that the ledger never calls a fix done that is not on
   the PR. A bug finding: `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-ledger move <pr> <id> resolved
   --fix <sha> --test <path>`; the harness runs the test on both commits. Any other: the same
   without `--fix` and `--test`.
7. If the harness says an earlier self-check left out a finding, its code may be fixed already:
   check that finding now, post the self-check for it and resolve it again.

**A correction worth keeping.** When the owner says how something should have been designed, in a
way that also holds for later work, suggest it as a rule: give the rule in one line of at most 300
characters on standard input to `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-github suggest-rule
<pr> --technology <a technology of the project, or all>`. The harness writes the `/add-rule` line
for the owner to post. Do not write that line yourself, and do not change a rule file for it. A
change that matters only to this ticket is not suggested. An `/add-rule` comment already posted is
a command for the harness: it needs no answer.
