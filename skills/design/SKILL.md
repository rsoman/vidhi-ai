---
name: design
description: Draw the screen changes a spec needs, in every state its ACs name, for the owner's approval (v1.1). Usage /vidhi:design <pr>.
disable-model-invocation: true
---

Spec 002 AC6, AC7. Active from v1.1.

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show
   designer --step`. If it fails, stop and report its message: this step runs only inside
   `harness-step`, which sets the role and the guard. Then read
   `${CLAUDE_PLUGIN_ROOT}/agents/designer.md` and act as the designer.
2. Read the spec, its ACs and the project's visual-language record.
3. Draw the default, loading, empty and error states and every state the ACs name, on mobile and
   desktop (tablet only where the layout differs), using only approved tokens and patterns.
4. Post one comment on the PR: per screen, the link, which AC and which state it shows. Revise from
   the owner's comments; there is no round limit.
