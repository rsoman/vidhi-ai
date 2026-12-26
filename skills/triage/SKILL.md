---
name: triage
description: Answer every open finding with accept or reject with evidence, and fix the accepted ones. Usage /vidhi:triage <pr>.
disable-model-invocation: true
---

Spec 002 AC17, AC18.

On GitHub, do every read, search, comment, push, pull request and label with
`uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-github` (`--help` lists its commands), never with `gh` or
`git push`. Longer text goes on standard input.

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show
   engineer --step`. If it fails, stop and report its message: this step runs only inside
   `harness-step`, which sets the role and the guard. Then read
   `${CLAUDE_PLUGIN_ROOT}/agents/engineer.md` and act as the engineer.
2. `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-ledger show <pr>`; work on findings with status
   `open`. Leave one with `owner_decides` alone: the owner answers it.
3. For each, reply in one PR comment: `R1 accept` or `R3 reject: <reason>` citing a test, rule,
   AC or ADR. A small finding is fixed like any other; only the owner can put one off, with
   `/defer <id>`.
4. Record each answer: `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-ledger move <pr> <id>
   accepted|disputed --reply "..."`.
5. Any rejected: the harness labels the PR `ai:disputed` when the move is saved. Fix the accepted
   ones now; disputes do not wait. The owner rules with `/uphold <id>` or `/dismiss <id>`.
   The harness's comment "Explanations in the code" names places with no explanation? Add a one-line
   docstring to each, also when there is no open finding, and push.
6. After fixing, `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-ledger move <pr> <id> resolved` (a bug
   needs `--fix <sha> --test <path>`).
