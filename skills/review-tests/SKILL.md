---
name: review-tests
description: Review scenarios, tests and the plan against the spec's ACs before any code exists. Usage /vidhi:review-tests <pr>.
disable-model-invocation: true
---

Spec 002 AC11.

On GitHub, do every read, search, comment, push, pull request and label with
`uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-github` (`--help` lists its commands), never with `gh` or
`git push`. Longer text goes on standard input.

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show
   lead-engineer --step`. If it fails, stop and report its message: this step runs only inside
   `harness-step`, which sets the role and the guard. Then read
   `${CLAUDE_PLUGIN_ROOT}/agents/lead-engineer.md` and act as the lead-engineer.
2. Read the spec ACs, the plan, the `.feature` files, the tests, the red evidence (the harness's comment
   "How the new tests fail") and the AC coverage
   list `harness-step` posted on the PR (it proves each AC has a tagged scenario, nothing more).
3. For each AC: is there a scenario that really tests it (not just a tag)? Negative and edge ACs
   covered? Assertions on observable behaviour, wording matching the AC, thin steps, deterministic,
   the testing rule followed? Does the contract make sense?
   Raise a finding for each row of the proof table that no scenario covers, unless its criterion is
   marked `Not testable by a scenario`.
   For each new test, ask: would code that meets the criterion pass it? Check each stand-in (fake
   reply, stub, fixture) against the code that reads it: every field that code needs must be there.
   A test that no correct code could pass is a blocking finding.
4. Post one comment: an AC coverage table (AC, scenarios, verdict), then findings `T1`, `T2`...
   ending with `<!-- harness-test-review v1 project=<id> blocking=<n> nonblocking=<m> -->` (`<id>`
   from `.harness/project.toml`).
5. Hand the findings to the ledger: `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-ledger add <pr>`
   with a JSON list on stdin (the fields of a finding: id, step, round, blocking, confidence, rule,
   file, line_start, line_end, evidence, bug, repro, plain).
   Also give each finding a `root_step`: the earliest step that could have
   prevented it, which is often not the step you are reviewing (`spec`, `design`, `plan`, `tests` or
   `code`, and `unknown` when you cannot tell). For `spec` or `plan` add `root_line`: the line that is
   wrong, or the one after which the missing words belong, such as `docs/plans/012-name.md:31`.
   Without it the step is recorded as unknown.
   Add `plain` to each finding: what a person who has never seen this change can read. It is what the owner reads when the finding needs a decision, and it is used for the
   issue if the finding is put off. It is an object with `title`, `in_short`, `what_happens`,
   `why_it_matters`, `what_should_happen` and `done_when`, each one or two plain sentences, with no
   code names and every term explained. Give `what_happens` with one example: the input or the
   events, and what the person then sees.

A finding with `harm` and status `dismissed` in `harness-ledger show <pr>` is an accepted risk:
the owner chose not to have that case handled. Raise nothing for the same case. A wider or different
case is still a finding, and so is anything about security.

Before you finish, say for each finding that was not closed when you started whether it is fixed
now, also when the owner fixed it by hand: `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-ledger check
<pr> <id> fixed` or `... check <pr> <id> not-fixed`. A bug is `fixed` only with `--fix <sha> --test
<path>` (for one the owner fixed by hand, their commit and a test added since); without them say `not-fixed`. Leave out findings about the plan and those that ask the
owner. The step is not finished without this.
