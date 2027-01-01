# CLAUDE.md

Rules for Claude Code in vidhi-ai, the AI delivery harness. The owner can run the harness on this
repository: steps from their computer (`.harness/project.toml`), and on GitHub the pipeline
(`.github/workflows/vidhi-pipeline.yml`) and the architecture review
(`.github/workflows/vidhi-architecture.yml`). These rules apply to all work, whether the
harness does it or not.

## Source of truth

- `docs/product/` says what the harness does today, per capability; `docs/system/` says how it is
  built today. They are the source of truth. Specs, plans and ADRs are the changes that produce them.
- Every PR keeps them current in the same PR: a spec change updates `docs/product/`, a code,
  plugin or workflow change updates `docs/system/` (spec 002 AC40). A code PR that leaves the system
  pages unchanged says why in its body (`Docs: no system change - <reason>`, plan 002). The reviewer treats drift as blocking.

## Blocking rules

1. Spec first: numbered ACs, approved by the owner in a spec-only PR, before any code.
2. Strict TDD: tests from the ACs first, shown failing, then code. Never weaken a test to get green.
3. Nothing merges without a maintainer's approval (`.github/CODEOWNERS`) and an independent reviewer on
   the PR.
4. Stack is Python and TypeScript. New tech needs an ADR, its own style section and the owner's OK
   (ADR 0001 section 6).
5. No feature is added for a second project until one exists (spec 001, out of scope).
6. Specs in a functional, product-owner voice; technical detail in ADRs, plans and PRs.
7. No em dashes, no emojis. LF line endings.
8. Never commit secrets, keys or `.env`.
9. Simple, readable code, in every language (`rules/core/readable-code.md`). Write simple code
   with no over-engineering, so a reader needs no long comment. Each function and class follows
   one plain flow: get inputs, check them if needed, do the work, check the result if needed,
   return it, and handle errors throughout. Use simple, clear names. Every function, method and
   class has a short docstring saying what it does in plain words. Comments are the exception,
   only for a line that is not obvious, and use no jargon, so a non-technical person can follow.
   No spec, AC, plan or ADR numbers in docstrings or comments. A missing or misleading docstring is
   a blocking review finding (owner, 2026-12-07, 2026-12-15, made simpler 2026-12-21).
10. vidhi-ai follows its own generic rules, `rules/core/architecture.md` included. Python code
   keeps the layers of ADR 0006 (`cli/`, `services/`, `config/`, `adapters/`, `core/`); CI checks
   the direction with import-linter, and that `cli/` never imports `adapters/` (ADR 0014). A new module, layer or outside system updates
   `docs/system/architecture.md` in the same PR.
11. Work done by hand also follows `rules/hand-run.md`: questions that can be answered with nothing
   else read, the six angles, and no choice settled by merging.
