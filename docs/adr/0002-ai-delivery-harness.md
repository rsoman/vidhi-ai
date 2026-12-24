# 0002: AI delivery harness with role agents, human gates and enforced guardrails

- **Status:** accepted (owner, 2026-12-07, by merging PR #3). In Vaikhari it was accepted by
  merging vaikhari-ai PR #59. Amended by
  [ADR 0010](0010-subscription-or-api-key.md).
- **Date:** 2026-12-05
- **Supersedes:** none

> **Carried over** from Vaikhari (ADR 0006, `rsoman/vaikhari-ai` at `6be70fb`, branch
> `harness-v1-agents`) unchanged in substance; only the numbering changed (spec 014 to 002, plan 014 to
> 002, ADR 0006 to 0002). Vaikhari paths and names below describe the first project, not the harness.
> How they map under ADR 0001 is in `docs/harness-v1-mapping.md`.

> **Changed in vidhi-ai (owner review, 2026-12-07).** Hand-writing the AI core was Vaikhari's own
> learning goal, not a property of the harness. For the harness the default is that the team writes
> all the code and people review and decide at the gates. Owner-only areas are a per-project setting
> (`owner_only` in `.harness/project.toml`, spec 001 AC11), empty unless the project names some.
> Vaikhari names its AI core there. Read "the owner hand-writes" below as "in projects that set
> owner-only areas".

## Context

Claude now builds the project's plumbing (frontend, CRUD, infra glue, test scaffolding) while the
owner hand-writes the AI core (prompts, output schemas, retrieval, graders, guardrails). The owner
works 10 to 15 hours a week and reviews every PR, so his attention is the scarcest resource. Claude
runs on his Claude Pro subscription, whose usage limits are shared between his own sessions and any
automated runs. Until now, a Claude session did everything for a feature in one long context, and
one reviewer agent (`review.yml`) checked the result.

Forces:

- An agent that writes the tests and the code can quietly bend one to fit the other.
- A reviewer that shares the builder's context tends to agree with it.
- Rules written only in prompts can be ignored by the model; rules enforced by code cannot.
- Each extra agent run spends subscription limits and adds wall-clock time.
- The process will change as the owner learns LLM engineering (evals, guardrails, orchestration),
  so its reasons must be written down to be revisited.

Spec 002 is the first implementation of this record.

## Options considered

1. **One general agent per feature, one reviewer.** Cheapest in runs. Same context writes scenarios,
   tests and code, so misreadings of the spec go unchecked until the final review.
2. **Role agents with handoffs through files and human gates.** A product owner writes acceptance
   criteria, an engineer writes scenarios, tests and code, a lead engineer reviews, QA tests. Each
   starts from a fresh context with its own tools. More runs, but each check is independent.
3. **A multi-agent framework (for example LangGraph or CrewAI) driving the steps.** More control
   over orchestration, but it is new tech to learn and run, and it duplicates what Claude Code
   already provides (subagents, slash commands, hooks).

## Decision

Option 2, chosen by the owner on 2026-12-05, built only from Claude Code features (agent files,
skills as slash commands, `PreToolUse` hooks), GitHub Actions and small Python scripts in `harness/`.

- Five roles: product-owner, designer (screen changes only), engineer, lead-engineer, qa. They do
  not talk to each other; they hand off through the spec, the design canvas, commits, PR comments
  and labels.
- Designs stay in the claude.ai design canvas, so the design steps run in Claude sessions, not in CI.
- Human gates: the owner approves the acceptance criteria and, for screen changes, the design, rules on disputed findings, and merges.
  No command passes a gate.
- The engineer may reject a finding with a reason; the owner has the last word.
- Hard limits (which role may write where, owner-only paths, tests frozen after the red commit) are
  enforced by hooks and CI, not only by prompts.
- Every step is a command the owner can run by hand; automation calls the same commands.
- In a project that sets owner-only areas, the same flow applies to the owner's hand-written work:
  the owner approves ACs, Claude writes scenarios and tests, the owner writes the code. A project
  with no owner-only areas has no hand-written work; the team writes all code.

## Consequences

- Easier: each check is independent; the owner reviews ACs instead of Gherkin; metrics per role
  show where defects come from and where tokens go.
- Harder: more runs per feature against Pro limits; more moving parts (agent files, hooks,
  workflow, labels) to keep consistent.
- The rulebook changes: rule 2 in `CLAUDE.md` and `testing.md` move from "approve Gherkin scenarios"
  to "approve acceptance criteria", in the same PR as this record. Specs approved earlier keep their
  Gherkin scenarios.
- Rule 8 in `CLAUDE.md` (CI never calls paid APIs) is about per-token API spend from tests and
  evals. Harness runs in CI use the owner's flat-rate subscription, are capped in turns and time,
  and start only on his label or comment, like the existing reviewer agent. They stay within rule 8;
  if the harness ever moves to an API key, it needs a new record.
- "Guardrails and token budget logic" in `CLAUDE.md`'s owner-only list means the tutor app's LLM
  guardrails. The harness hooks and turn caps are delivery plumbing that Claude may write, but no
  agent role may change them (the hook blocks `harness/`).
- Revisit when: the first three features show their usage share of the subscription window; the
  owner's evals milestone (M2) makes it possible to evaluate the agents themselves; or the harness
  moves to its own repository.
