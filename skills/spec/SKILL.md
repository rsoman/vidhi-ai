---
name: spec
description: Write a functional spec with numbered ACs from a ready issue and open it as a draft PR for the owner's approval. Usage /vidhi:spec <issue>.
disable-model-invocation: true
---

Spec 002 AC3 to AC5.

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show
   product-owner --step`. If it fails, stop and report its message: this step runs only inside
   `harness-step`, which sets the role and the guard. Then read
   `${CLAUDE_PLUGIN_ROOT}/agents/product-owner.md` and act as the product-owner.
2. Read the issue, the roadmap if the project has one, `docs/adr/`, any design records, existing
   `specs/` and `docs/product/`.
3. Owner-only work (`[paths] owner_only` in `.harness/project.toml`)? Comment why, label the issue
   `ai:needs-human`, stop.
4. Gaps the issue leaves open, or conflicts with an accepted ADR or design record: post numbered
   questions on the issue, each with a recommended answer and naming any conflict, label it
   `ai:needs-human`, stop. One round before drafting; a second only if the answers open new gaps.
5. Write `specs/NNN-name.md` with the next free number, from `specs/_template.md` if the project has
   one, else `${CLAUDE_PLUGIN_ROOT}/templates/spec.md`: goal, out of scope, journeys, assumptions
   (possibly empty), ACs with a source each. Update or add the capability page in `docs/product/`.
6. Branch `spec-NNN-name`, commit, push, open a draft PR labelled `owner:ai` and `ai:spec-review`
   that closes the issue. Say in the PR that it waits for an approver's spec approval; never write
   the approval command itself.
