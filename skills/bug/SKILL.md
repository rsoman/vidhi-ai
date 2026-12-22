---
name: bug
description: Triage a bug issue against the spec and AC it breaks, then hand it to the engineer for a failing repro. Usage /vidhi:bug <issue>.
disable-model-invocation: true
---

Spec 002 AC25, AC26, changed by spec 041.

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show
   lead-engineer --step`. If it fails, stop and report its message: this step runs only inside
   `harness-step`, which sets the role and the guard. Then read
   `${CLAUDE_PLUGIN_ROOT}/agents/lead-engineer.md` and act as the lead-engineer.
2. Find what the bug breaks: a spec AC, or a page criterion, a numbered row of a product page such
   as `BUG-1`. For a page criterion run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-page-criteria
   find <id> --base <default branch>`: only a criterion already on the default branch counts, so
   one added by the bug's own PR does not. A criterion marked not yet working with a linked bug
   issue counts. A planned criterion does not: say it is not built yet. Post a triage comment
   naming the id. When the criterion's Source cites a spec AC, the comment names both, so the two
   are not read as two behaviours. Breaks neither a spec AC nor a page criterion? Label the issue
   `ai:needs-spec`, say that neither covers it and which spec it would change, stop.
3. Say in the triage comment what the reproduction test should show. The engineer then writes it
   in `harness-step bug-repro <issue>`, and `harness-step bug-check <pr>` checks it.
