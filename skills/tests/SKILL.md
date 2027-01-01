---
name: tests
description: Write the Gherkin scenarios and failing tests for an approved spec and plan. Usage /vidhi:tests <pr>.
disable-model-invocation: true
---

Spec 002 AC8 to AC10. `harness-step` has already checked an approver's spec approval, and the
plan's approval where the spec needs one.

On GitHub, do every read, search, comment, push, pull request and label with
`uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-github` (`--help` lists its commands), never with `gh` or
`git push`. Longer text goes on standard input.

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show
   engineer --step`. If it fails, stop and report its message: this step runs only inside
   `harness-step`, which sets the role and the guard. Then read
   `${CLAUDE_PLUGIN_ROOT}/agents/engineer.md` and act as the engineer.
2. Read the approved spec, existing `.feature` files and helpers, and the rules you loaded. If the
   PR has a `Design approved` comment, the newest one names the screens to build: read the version
   it links.
3. Read the approved plan, `docs/plans/NNN-name.md`: write the tests its `## Tests` list names.
   Never change an approved plan: the push is refused. When the plan is wrong, say why on standard
   input to `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-github plan-problem <pr>`, then stop. On a
   spec that needs no plan review, update the plan in the same PR and say why in a comment.
   **A redo.** When the plan was revised after the tests, change only the test files its
   `## Tests to redo` lists: the push is refused otherwise. Each file marked change or add needs a
   test that fails now; one marked remove is deleted or loses tests. Another frozen test that has to
   change is a dispute: `harness-test-dispute`, then stop.
4. Scenarios from the ACs through the public API or UI, each tagged `@ACn`; every AC has at least
   one. Use the spec's proof table: each row says how to cause the case and what is seen, so each
   row gets a scenario with those exact messages. An older spec has no table. Tag the Feature line
   (or each scenario) `@spec-NNN` with the spec's number, because every spec numbers its ACs from AC1 and the tag says which spec a scenario belongs to. Put `@ACn` only
   on scenarios, never on the Feature or in prose. Commit `Scenarios: <spec>`.
5. Tests plus stubs only (`NotImplementedError`, 501 routes). Run them; they must fail by assertion
   or `NotImplementedError`. Commit `Red: <spec>` and push. The harness puts the failing output
   on the PR itself. Every Python function in a file you change has a one-line docstring, tests
   included.
6. Ask of each new test: would code that meets the criterion pass it? For each stand-in (fake
   reply, stub, fixture), check every field it needs against the code that reads it. When no correct
   code could pass a test, put it right.
7. Run the early check: `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-new-tests check <pr>`. Commit
   and push before the first check, so nothing is lost if the run stops. Fix everything under
   `To fix:` (only in this PR's tests and scenarios), commit, push and check again, at most 3 times.
   You never change a test for a line under `Not judged:`, unless that line says to see whether
   the test causes it. When the last check is not clean, say why in a comment on the PR.
8. After you finish, `harness-step` checks that every AC has a tagged scenario and posts the list on
   the PR; add the scenarios it names with a new `Scenarios:` commit. Then it runs the mechanical
   red check; fix any test it names with a new `Red:` commit.
