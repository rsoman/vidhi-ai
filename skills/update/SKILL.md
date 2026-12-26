---
name: update
description: Merge the default branch into a PR that conflicts with it, keeping both sides. Usage /vidhi:update <pr>.
disable-model-invocation: true
---

Spec 056 AC6. `harness-step` has already started the merge in this checkout, without committing it.
The environment variable `VIDHI_CONFLICTS` lists the files that conflict.

On GitHub, do every read, search, comment, push, pull request and label with
`uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-github` (`--help` lists its commands), never with `gh` or
`git push`. Longer text goes on standard input.

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show
   engineer --step`. If it fails, stop and report its message: this step runs only inside
   `harness-step`, which sets the role and the guard. Then read
   `${CLAUDE_PLUGIN_ROOT}/agents/engineer.md` and act as the engineer.
2. Run `git status` and open each file that conflicts. Keep what both sides meant, and remove every
   conflict mark. You may write these files in this run, whatever their folder. On a product page,
   keep the rows of both sides. In a test file, leave the branch's lines as they are and add what
   the default branch added at the end.
3. A frozen test that the merge breaks: do not change it. Hand it over with `harness-test-dispute`,
   as step 5 of `skills/implement/SKILL.md` says, but do not stop: finish steps 4 and 5 with the
   test unchanged, so that the merge is kept.
4. Run the project's checks and fix what the merge broke in your own area.
5. Commit the merge with `git commit --no-edit`, then push. The step is finished only when the
   merge is on the PR and no conflict mark is left.
