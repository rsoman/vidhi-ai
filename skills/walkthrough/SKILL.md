---
name: walkthrough
description: Explain every changed file of a finished PR, functional then technical, mapped to the ACs, as a PR comment and a learning file. Usage /vidhi:walkthrough <pr>.
disable-model-invocation: true
---

Spec 054. The owner asks for this when they want the change explained; nothing waits for it.

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show
   engineer --step`. If it fails, stop and report its message: this step runs only inside
   `harness-step`, which sets the role and the guard. Then read
   `${CLAUDE_PLUGIN_ROOT}/agents/engineer.md` and act as the engineer.
2. Read the final diff, the spec and the plan. Link the approved plan from the newest
   `Plan approved` comment; with none (no review was needed), link the plan file.
3. Write one coherent walkthrough from `${CLAUDE_PLUGIN_ROOT}/templates/walkthrough.md`: what the PR
   gives the owner, the flow, then file by file (what it does for the user and which AC, then how
   the code does it), tests, and asks for the owner.
4. Post it as a PR comment ending with this marker, with the full head sha from `git rev-parse
   HEAD` on the pushed PR head (never a short sha):

   `<!-- harness-walkthrough v1 project=<id> head=<the full 40-character head sha> -->`

5. Save a copy in the owner's learning folder outside git, if the owner named one.
6. A later push makes this walkthrough out of date; it names its commit, and nothing warns.
