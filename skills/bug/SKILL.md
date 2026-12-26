---
name: bug
description: Triage a bug issue against the spec and AC it breaks, then hand it to the engineer for a failing repro. Usage /vidhi:bug <issue>.
disable-model-invocation: true
---

Spec 002 AC25, AC26, changed by spec 041.

On GitHub, do every read, search, comment, push, pull request and label with
`uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-github` (`--help` lists its commands), never with `gh` or
`git push`. Longer text goes on standard input.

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
3. Before anyone writes a test, say in the triage comment, also when nothing covers the bug:

   ### Simplest fix

   The simplest fix for the whole kind of problem, not only for the reported example. Read the code
   first. If the reported example needs a narrower fix, say why.

   ### How it can fail

   What that fix would still miss, and what it could break, each with an example.

   The step fails without both headings and an answer under each.
4. Look for the bug in the specs and in `docs/plans/`: has an approved one accepted this behaviour as a
   risk, a known limit or out of scope? If so, quote the line with a link in the triage comment, say
   what a fix would cost and gain, ask the owner whether to fix it, and end the comment with
   `<!-- harness-accepted-risk v1 project=<id> -->` (`<id>` from `.harness/project.toml`). The harness
   then holds the bug and tells the owner how to answer. Do not ask again when an approver has already
   answered in a `/run-next` comment.
5. Say in the triage comment what the reproduction test should show. The engineer then writes it
   in `harness-step bug-repro <issue>`, and `harness-step bug-check <pr>` checks it.
