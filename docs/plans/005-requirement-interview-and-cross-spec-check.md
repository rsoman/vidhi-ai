# Plan 005: Requirement interview and cross-spec check, technical design

Technical plan for `specs/005-requirement-interview-and-cross-spec-check.md` (issue #22). The spec
says what and why; this plan says how. Tests are tagged `spec005_ACn`. No new decision record:
nothing here adds technology or changes how the harness is put together.

This plan is a change record. The current design lives in `docs/system/`.

## Contract

The product owner's behaviour is set by text the model reads, not by code. So the contract is the
text and where it lives:

| File | Read by | Carries |
|---|---|---|
| `skills/issue/SKILL.md` | `/vidhi:issue` | AC1 to AC8: read first, the interview, `--short`, the shown understanding, the draft |
| `skills/spec/SKILL.md` | `/vidhi:spec` | AC9 to AC16: the cross-spec check, one round of questions, the PR's `## Cross-spec check` section |
| `rules/roles/product-owner.md` | every product-owner run (`harness-rules show product-owner`) | the blocking rules: one question at a time, compare with every spec, never override an approved AC |
| `agents/product-owner.md` | both steps | what the role does, in one place |
| `project-template/.github/ISSUE_TEMPLATE/{feature,bug}.yml` | the owner, on GitHub | optional fields `decisions` (AC7) and `open_decisions` (AC5) |

Usage: `/vidhi:issue [--short] <rough line>`. `--short` (or asking for the short Q&A before the
first question) gives the v0.1.0 behaviour (AC8).

## Changes

- `skills/issue/SKILL.md` rewritten: depth choice; read specs, product pages, ADRs, design records
  and open issues; report duplicates, what is known and the number of open decisions; a decision
  tree over the AC4 topics; one question at a time with a recommendation and reason, only when its
  prerequisites are answered; visual questions recorded for the design step; stop on "nothing
  open" or the owner's word; show each decision with its answer; draft with the two new fields;
  create only on yes.
- `skills/spec/SKILL.md`: a new step 4 (cross-spec check), step 5 widened to one round with every
  kind of question, step 6 and 7 for enhancements not taken and replaced ACs, step 8 for the PR
  section. Spec 002 AC3 to AC5 are unchanged.
- Product-owner rule and agent updated to match.
- Both issue forms gain two optional fields at the end. Not required, so an issue made by hand
  still passes (spec 002 AC2 unchanged).
- Docs: product page criteria SPEC-6 to SPEC-21 `built`, the SPEC-1 history row marked approved;
  spec 005 status; `docs/system/technical-design.md` steps table and a short paragraph; changelog.

## Checks

- **C1** (AC1 to AC17) `tests/test_requirement_interview.py` reads the real files and checks that
  each AC's instruction is present, case-blind and across line wraps, and that both forms have the
  two fields. It proves the instruction is there, not that a model follows it.
- **C2** (AC1 to AC8, manual) The owner's first real `/vidhi:issue` on a project: one question at
  a time, a recommendation each, the decisions shown before the draft and kept in the issue.
- **C3** (AC9 to AC16, manual) The first `/vidhi:spec` after this ships: the PR has the
  `## Cross-spec check` section with every spec and product page named.

The harness does not run on its own repository until the MVP (CLAUDE.md), so C2 and C3 happen on
Vaikhari or another project.

## Non-behavioural criteria

- [ ] Lint, format, types and tests pass.
- [ ] No em dashes, LF endings in every team file (`tests/test_team_files.py`).
