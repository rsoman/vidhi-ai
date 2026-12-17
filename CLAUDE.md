# CLAUDE.md

Rules for Claude Code in vidhi-ai, the AI delivery harness. The harness does not run on this
repository until the MVP (spec 001), so these rules are followed by hand. The one exception is the architecture review, which an owner
can run on this repository (`.harness/project.toml`, `.github/workflows/vidhi-architecture.yml`).

## Source of truth

- `docs/product/` says what the harness does today, per capability; `docs/system/` says how it is
  built today. They are the source of truth. Specs, plans and ADRs are the changes that produce them.
- Every PR keeps them current in the same PR: a spec change updates `docs/product/`, a code,
  plugin or workflow change updates `docs/system/` (spec 002 AC40). A code PR that leaves the system
  pages unchanged says why in its body (`Docs: no system change - <reason>`, plan 002). The reviewer treats drift as blocking.

## Blocking rules

1. Spec first: numbered ACs, approved by the owner in a spec-only PR, before any code.
2. Strict TDD: tests from the ACs first, shown failing, then code. Never weaken a test to get green.
3. Nothing merges without the owner's review and an independent reviewer on the PR.
4. Stack is Python and TypeScript. New tech needs an ADR, its own style section and the owner's OK
   (ADR 0001 section 6).
5. No feature is added for a second project until one exists (spec 001, out of scope).
6. Specs in a functional, product-owner voice; technical detail in ADRs, plans and PRs.
7. No em dashes, no emojis. LF line endings.
8. Never commit secrets, keys or `.env`.
9. Readable code, in every language: every function, method and class has a docstring or comment
   that says what it does and why. A non-trivial one also says how, step by step, and tricky lines
   get their own comment. Anyone, person or AI, must be able to understand the code without asking
   an AI to explain it. A missing or stale explanation is a blocking review finding (owner,
   2026-12-07). Explain in plain words: no spec, AC, plan or ADR numbers in docstrings or comments
   (owner, 2026-12-15).
10. vidhi-ai follows its own generic rules, `rules/core/architecture.md` included. Python code
   keeps the layers of ADR 0006 (`cli/`, `services/`, `config/`, `adapters/`, `core/`); CI checks
   the direction with import-linter. A new module, layer or outside system updates
   `docs/system/architecture.md` in the same PR.
