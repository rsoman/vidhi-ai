---
name: walkthrough
description: Explain the logic of a finished PR at the level of the feature, mapped to the ACs, as a PR comment and a learning file. Usage /vidhi:walkthrough <pr>.
disable-model-invocation: true
---

Spec 054. The owner asks for this when they want the change explained; nothing waits for it.

On GitHub, do every read, search, comment, push, pull request and label with
`uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-github` (`--help` lists its commands), never with `gh` or
`git push`. Longer text goes on standard input.

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show
   engineer --step`. If it fails, stop and report its message: this step runs only inside
   `harness-step`, which sets the role and the guard. Then read
   `${CLAUDE_PLUGIN_ROOT}/agents/engineer.md` and act as the engineer.
2. Read the final diff, the spec and the plan. Link the approved plan from the newest
   `Plan approved` comment; with none (no review was needed), link the plan file.
3. Write one coherent walkthrough from `${CLAUDE_PLUGIN_ROOT}/templates/walkthrough.md`, keeping
   every part and its name. Explain the logic at the level of the feature, never file by file,
   class by class or function by function. Name at most 10 files under "Where to look". The step
   fails when a part is missing or empty.
4. Post it as a PR comment ending with this marker, with the full head sha from `git rev-parse
   HEAD` on the pushed PR head (never a short sha):

   `<!-- harness-walkthrough v1 project=<id> head=<the full 40-character head sha> -->`

5. Save a copy in the owner's learning folder outside git, if the owner named one.
6. A later push makes this walkthrough out of date; it names its commit, and nothing warns.
