---
name: spec-answer
description: The product owner answers each open spec review finding by changing the spec or rejecting the finding with evidence. Usage /vidhi:spec-answer <pr>.
disable-model-invocation: true
---

The product owner's answers to QA's spec review (spec 037).

On GitHub, do every read, search, comment, push, pull request and label with
`uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-github` (`--help` lists its commands), never with `gh` or
`git push`. Longer text goes on standard input.

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show
   product-owner --step`. If it fails, stop and report its message: this step runs only inside
   `harness-step`, which sets the role and the guard. Then read
   `${CLAUDE_PLUGIN_ROOT}/agents/product-owner.md` and act as the product-owner.
2. `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-ledger show <pr>`; work on the spec review's
   findings (step `spec-review`) with status `open`, `accepted` or `upheld`. An `accepted` one was not
   closed the last time: read the owner's comments since then, they may hold the answer. Leave an
   `open` one with `owner_decides` alone: the owner answers it.
3. For each finding, either:
   - accept it: change the spec, with the criterion's row in the proof table (and the product page if
     needed) on the PR's branch, run the spec check, commit and push, then `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-ledger move <pr>
     <id> accepted --reply "..."` followed by `... move <pr> <id> resolved`; or
   - reject it with evidence from a spec, an approved criterion, the glossary or the issue:
     `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-ledger move <pr> <id> disputed --reply "..."`.
     A rejected finding goes to the owner, who rules with `/uphold <id>` or `/dismiss <id>`.
   An `accepted` or `upheld` finding cannot be rejected any more. When you cannot close it, leave it
   as it is and say in a comment on the PR what is missing: the owner decides next.
4. A small finding is answered like any other; only the owner can put one off, with
   `/defer <id>`.
5. Never approve the spec or post an owner command, and never change an approved spec; change only
   the spec the PR adds.

**A correction worth keeping.** When the owner says how something should have been designed, in a
way that also holds for later work, suggest it as a rule: give the rule in one line of at most 300
characters on standard input to `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-github suggest-rule
<pr> --technology <a technology of the project, or all>`. The harness writes the `/add-rule` line
for the owner to post. Do not write that line yourself, and do not change a rule file for it. A
change that matters only to this ticket is not suggested. An `/add-rule` comment already posted is
a command for the harness: it needs no answer.
