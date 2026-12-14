---
name: bug
description: Triage a bug issue against the spec and AC it breaks, then hand it to the engineer for a failing repro. Usage /vidhi:bug <issue>.
disable-model-invocation: true
---

Spec 002 AC25, AC26.

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show
   lead-engineer --step`. If it fails, stop and report its message: this step runs only inside
   `harness-step`, which sets the role and the guard. Then read
   `${CLAUDE_PLUGIN_ROOT}/agents/lead-engineer.md` and act as the lead-engineer.
2. Find the spec and AC the bug breaks and post a triage comment naming them. None? Label the issue
   `ai:needs-spec`, say which spec it would change, stop.
3. Say in the triage comment what the reproduction test should show. The engineer then adds it on
   branch `bug-<issue>` (commit `Red: bug #<issue>`, draft PR labelled `owner:ai` and `bug`), and
   `harness-step bug-check <pr>` checks it.
