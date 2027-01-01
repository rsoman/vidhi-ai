---
name: implement
description: Make the frozen failing tests pass, test by test, in commits that name their ACs. Usage /vidhi:implement <pr>.
disable-model-invocation: true
---

Spec 002 AC12, AC13. `harness-step` has already checked that no blocking `T` finding is open.

On GitHub, do every read, search, comment, push, pull request and label with
`uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-github` (`--help` lists its commands), never with `gh` or
`git push`. Longer text goes on standard input.

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show
   engineer --step`. If it fails, stop and report its message: this step runs only inside
   `harness-step`, which sets the role and the guard. Then read
   `${CLAUDE_PLUGIN_ROOT}/agents/engineer.md` and act as the engineer.
2. Read the spec, the approved plan and the frozen tests. Run the failing tests. When the plan
   must change, update the plan in this PR and say why in the PR body (spec 012 AC14).
3. Make one pass with the smallest change; add unit tests for internal logic as you go (new tests
   are fine; frozen ones may not change); refactor while green. Repeat.
   Every Python function, method and class in a file you change has a one-line docstring, tests
   included. The harness checks it after this step.
4. Commit per AC or small group: `Implement AC4-AC6: <what>`.
5. A frozen test looks wrong? Do not change it. Hand the dispute to the harness, then stop:

   ```
   uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-test-dispute <pr> <<'EOF'
   [{"test": "test_adds", "file": "tests/test_sum.py", "change": "Expect 3, because ..."}]
   EOF
   ```

   Name each test, its file and the change you propose. When you already pushed commits in this
   run, post the self-check (step 7) first. The owner answers, and the work goes on by itself.
6. Update the `docs/system/` pages the plan names. Run the project's checks and 80% changed-lines
   coverage. Fill in the PR template.
7. Self-check, before you push. Search the project for everything that uses what you changed, and run
   or read it to see that it still works. Try inputs that must still be accepted as well as those
   that must be refused. Post one comment:

   ## Self-check

   ### What else uses this

   Each place that uses the changed code, and what you did to make sure it still works. Nothing uses
   it? Say how you looked.

   A problem you find is fixed now, with a test, before the push. The step is not finished without
   this comment.
   Then: commit your work, then run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-explanations check <pr>`
   before you push. It names each place with no explanation: add what it names, commit and run it
   again. It reads committed work only, and posts nothing.
8. Over about 400 changed lines with no reason given: post a proposed stacked split, do not mark
   ready. Otherwise push and mark the PR ready with `uvx --from "${CLAUDE_PLUGIN_ROOT}"
   harness-ledger ready <pr>`; it refuses while a dispute is open, then report that and stop.

**A correction worth keeping.** When the owner says how something should have been designed, in a
way that also holds for later work, suggest it as a rule: give the rule in one line of at most 300
characters on standard input to `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-github suggest-rule
<pr> --technology <a technology of the project, or all>`. The harness writes the `/add-rule` line
for the owner to post. Do not write that line yourself, and do not change a rule file for it. A
change that matters only to this ticket is not suggested. An `/add-rule` comment already posted is
a command for the harness: it needs no answer.
