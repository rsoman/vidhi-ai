---
name: review-tests
description: Review scenarios, tests and the plan against the spec's ACs before any code exists. Usage /vidhi:review-tests <pr>.
disable-model-invocation: true
---

Spec 002 AC11.

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show
   lead-engineer --step`. If it fails, stop and report its message: this step runs only inside
   `harness-step`, which sets the role and the guard. Then read
   `${CLAUDE_PLUGIN_ROOT}/agents/lead-engineer.md` and act as the lead-engineer.
2. Read the spec ACs, the plan, the `.feature` files, the tests, the red evidence and the AC coverage
   list `harness-step` posted on the PR (it proves each AC has a tagged scenario, nothing more).
3. For each AC: is there a scenario that really tests it (not just a tag)? Negative and edge ACs
   covered? Assertions on observable behaviour, wording matching the AC, thin steps, deterministic,
   the testing rule followed? Does the contract make sense?
   Raise a finding for each row of the proof table that no scenario covers, unless its criterion is
   marked `Not testable by a scenario`.
4. Post one comment: an AC coverage table (AC, scenarios, verdict), then findings `T1`, `T2`...
   ending with `<!-- harness-test-review v1 project=<id> blocking=<n> nonblocking=<m> -->` (`<id>`
   from `.harness/project.toml`).
5. Hand the findings to the ledger: `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-ledger add <pr>`
   with a JSON list on stdin (the fields of a finding: id, step, round, blocking, confidence, rule,
   file, line_start, line_end, evidence, bug, repro).
   Also give each finding a `root_step`: the step where the mistake behind it was made (`spec`, `design`, `plan`, `tests` or `code`, and `unknown` when you cannot tell).
