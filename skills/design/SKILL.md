---
name: design
description: Draw the screen changes a spec needs, in every state its ACs name, using the project's design system, for the owner's approval (v1.1). Usage /vidhi:design <pr>.
disable-model-invocation: true
---

Spec 002 AC6, AC7 and spec 009 AC5 to AC7. Active from v1.1.

On GitHub, do every read, search, comment, push, pull request and label with
`uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-github` (`--help` lists its commands), never with `gh` or
`git push`. Longer text goes on standard input.

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show
   designer --step`. If it fails, stop and report its message: this step runs only inside
   `harness-step`, which sets the role and the guard. harness-step has already checked that an
   approver approved the ACs and that the spec changes screens. Then read
   `${CLAUDE_PLUGIN_ROOT}/agents/designer.md` and act as the designer.
2. Read, in this order:
   - the spec and its ACs;
   - the project's design system: the paths listed under `[design] system` in
     `.harness/project.toml` (tokens, components, patterns and the visual-language record). Read
     every file in each folder;
   - the existing screens the spec touches, found from the spec and the code. Read them only.
3. If `[design] system` is missing, empty, or names a path that cannot be found, the project has no
   design system. Say so in the first line of your PR comment, then propose a minimal one in that
   comment: colours, type, spacing and the few components this spec needs. Draw no screen until the
   owner approves it in a reply. Once approved, write it to the first path under `[design] system`
   (or tell the owner which path to name there if none is set), and then go on to step 4. Never
   invent a token inside a screen design.
4. Draw the default, loading, empty and error states and every state the ACs name, on mobile and
   desktop (tablet only where the layout differs), using only tokens, components and patterns the
   design system holds.
5. If a screen needs something the design system does not hold, do not use it. Propose the addition
   in a separate comment, say which screen and state need it, and wait for the owner's reply. Once
   the owner approves it, add it to the design system files, and only then use it.
6. Post one comment on the PR: per screen, the link, which AC and which state it shows. Revise from
   the owner's comments; there is no round limit. End this comment with the line
   `<!-- harness-design v1 project=<id> -->`, with the project's id, so the approved version can be
   linked.
