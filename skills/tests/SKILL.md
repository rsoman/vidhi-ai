---
name: tests
description: Write the technical plan, Gherkin scenarios and failing tests for an approved spec. Usage /vidhi:tests <pr>.
disable-model-invocation: true
---

Spec 002 AC8 to AC10. `harness-step` has already checked an approver's spec approval.

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show
   engineer --step`. If it fails, stop and report its message: this step runs only inside
   `harness-step`, which sets the role and the guard. Then read
   `${CLAUDE_PLUGIN_ROOT}/agents/engineer.md` and act as the engineer.
2. Read the approved spec, existing `.feature` files and helpers, and the rules you loaded. If the
   PR has a `Design approved` comment, the newest one names the screens to build: read the version
   it links.
3. Plan: write or extend `docs/plans/NNN-name.md` from `docs/plans/_template.md` if the project has
   one, else `${CLAUDE_PLUGIN_ROOT}/templates/plan.md` (endpoints, shapes, error codes, modules, the
   system pages that will change). Owner-only areas: shape only. A new ADR is needed? Comment the
   question, label `ai:needs-human`, stop.
4. Scenarios from the ACs through the public API or UI, each tagged `@ACn`; every AC has at least
   one. Tag the Feature line (or each scenario) `@spec-NNN` with the spec's number, because every
   spec numbers its ACs from AC1 and the tag says which spec a scenario belongs to. Put `@ACn` only
   on scenarios, never on the Feature or in prose. Commit `Scenarios: <spec>`.
5. Tests plus stubs only (`NotImplementedError`, 501 routes). Run them; they must fail by assertion
   or `NotImplementedError`. Commit `Red: <spec>`, push, and paste the failing output under "Red
   evidence" in the PR.
6. After you finish, `harness-step` checks that every AC has a tagged scenario and posts the list on
   the PR; add the scenarios it names with a new `Scenarios:` commit. Then it runs the mechanical
   red check; fix any test it names with a new `Red:` commit.
