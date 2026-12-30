---
name: choice-challenge
description: The lead engineer judges the options of the plan step's choices before the owner is asked. Changes no file. Usage /vidhi:choice-challenge <pr>.
disable-model-invocation: true
---

On GitHub, do every read, search, comment and label with
`uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-github` (`--help` lists its commands), never with `gh` or `git push`.
Longer text goes on standard input.

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show
   lead-engineer --step`. If it fails, stop and report its message: this step runs only inside
   `harness-step`, which sets the role and the guard. Then read
   `${CLAUDE_PLUGIN_ROOT}/agents/lead-engineer.md` and act as the lead-engineer.
2. Read the approved spec, the comments on the PR and the code the options touch. The choices to
   judge are written at the end of the message that started you, numbered, each option with its
   four points. When there are none there, stop and say so.
3. Post one comment with a heading for every option, exactly `### Choice 1 option a`. Under it say,
   in one or two plain sentences, whether its four points hold (what you get, what it adds, what can
   go wrong, when picking the recommended option would be wrong) and what is missing or worse than
   said. Do not
   trust the words: check the code. The step fails when one heading is missing or empty.
4. Change no file, add no finding and post no owner command.
