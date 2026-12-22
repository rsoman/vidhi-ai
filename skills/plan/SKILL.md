---
name: plan
description: Write or revise the implementation plan for an approved spec, for the owner to read before any test is written. Usage /vidhi:plan <pr>.
disable-model-invocation: true
---

Spec 012 AC1 to AC6. `harness-step` has already checked the spec approval, and the design approval
on a screen change.

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show
   engineer --step`. If it fails, stop and report its message: this step runs only inside
   `harness-step`, which sets the role and the guard. Then read
   `${CLAUDE_PLUGIN_ROOT}/agents/engineer.md` and act as the engineer.
2. Read the approved spec, the code it touches, the rules you loaded and every comment on the PR.
   If the PR has a `Design approved` comment, the newest one names the screens to build.
3. Write or revise `docs/plans/NNN-name.md`, NNN being the spec's number, from
   `docs/plans/_template.md` if the project has one, else
   `${CLAUDE_PLUGIN_ROOT}/templates/plan.md`. Say what the spec leaves open and do not restate the
   spec: the parts that change and why; new or changed types, functions and data; the tests you
   will write for each AC; the risks; and the options you rejected, each with its reason. Under
   `## Tests`, name every AC on its own line (`- AC1: ...`).
4. Write no tests and no code: change nothing outside `docs/plans/`. The step fails if you do.
5. A new architecture decision (ADR) is needed? Comment the question, label `ai:needs-human`,
   stop.
6. The owner's comments since your last plan are questions or changes, the lines under a
   `/revise-plan` command included. Answer each one in a
   reply, revise the plan where the answer changes it, and say what changed. Round after round,
   as often as the owner asks.
7. Commit `Plan: <spec>`, push, and comment a short summary with a link to the plan. Say that the
   owner can ask questions, and, when the spec needs a plan review, that the tests wait for an
   approver's plan approval. Never write the approval command itself.
