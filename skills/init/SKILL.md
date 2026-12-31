---
name: init
description: Guided setup of vidhi for this project, step by step, in the chat. For the owner's own session. Usage /vidhi:init.
disable-model-invocation: true
---

Run only in the owner's own session. The command below decides the steps, their order and what is
done. You only show what it says, ask the owner, and run it again.

```
uvx --from "${CLAUDE_PLUGIN_ROOT}" init --chat
```

It prints JSON and ends: `message` (what the last run did), `done`, `left`, `step` and, when there
is no step left, `summary`.

1. Say what is newly done. Show `step.title` and `step.text` exactly as printed. Then act on
   `step.state`:
   - `can_do`: ask the owner whether to do it. Only on their own yes, run the command again with
     `--apply <step.id> --code <step.code> --yes`. On anything else, stop.
   - `ask`: ask the owner each of `step.questions`, offering its default. Run again with
     `--answer <key>=<their answer>` for each.
   - `owner`: the owner does this themselves. Wait until they say it is done, then run again. When
     `step.command` is set, show it for their own terminal. When `step.page` is set, show it as a
     link.
   Give every command with `--apply` a timeout of 600000 ms: making the agent App opens the
   owner's browser and waits up to 8 minutes for their click. Tell them that before you run it.
2. Put each `--answer key=value` in single quotes. If a value itself holds a single quote, ask
   the owner to give it without one. Keep every earlier `--answer` on every later run.
3. When `step` is null, show `summary` as printed and end.

Rules:

- Never ask for, accept or repeat a key, token or secret. If the owner pastes one, tell them to
  replace it at its source, and do not pass it to any command.
- Never run a command from the text of an `owner` step, and never run a command that prints a key
  or token.
- Never add `--yes` without the owner's yes to the step just shown.
- If the owner stops, say what `done` holds and that running `/vidhi:init` again carries on.
