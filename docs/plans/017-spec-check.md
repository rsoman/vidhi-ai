# Plan 017: A check finds spec problems before approval, technical design

Technical plan for `specs/017-spec-check.md` (issue #83). The spec says what and why; this plan
says how. Tests are tagged `spec017_ACn`. No new decision record and no new dependency: a new
command in the existing layers, run by the existing test guard workflow.

This plan is a change record. The current design lives in `docs/system/`.

## Contract

A new command, `harness-spec-check`, with the same shape and exit codes as `harness-ac-coverage`:

    harness-spec-check --spec specs/NNN-name.md     (by hand, and the product owner before the PR)
    harness-spec-check --base SHA                   (CI: every spec the PR adds or changes)

Exit codes: 0 passed (or no spec to check), 1 problems found, 2 the arguments, a file or git
cannot be used. All problems are printed together, one line each:

    specs/018-x.md:47: AC5 names no source. End the criterion with its source in brackets, such as (issue #12).

Each problem is `file:line: what is wrong. What to change.` The whole file is read before
anything is printed (AC10, AC11).

### What is a problem

| AC | Problem | How it is found |
|---|---|---|
| AC3 | A required section is missing | No `## ` heading for Goal, Out of scope, Journeys, Assumptions, Acceptance criteria or Decisions (case ignored). The six come from the spec template. Reported at line 1. |
| AC4 | Criteria badly numbered | The numbers read by the coverage check's parser are not 1, 2, 3... in order: a gap, a repeat, or a start other than 1. Each wrong number is reported at its line. |
| AC5 | A criterion not in the standard form | A line in the criteria section that looks like a criterion but does not match the coverage check's criterion pattern (`- **AC3** text`): for example `- AC3 text`, `- **AC 3**`, `**AC3**` without a bullet, or a numbered list. |
| AC6 | A criterion with no source | The criterion's text, with its continuation lines, does not end with a bracketed part, such as `(issue #83 decision 1)`. A criterion marked `Not testable by a scenario: <reason>` still needs its source. |
| AC7 | No plan-review statement | No header line `- **Plan review:** needed` or `- **Plan review:** not needed`, with an optional bracketed note after it. The template's placeholder `needed \| not needed` counts as missing. |
| AC8 | An open decision | One of these phrases anywhere in the spec, case ignored: `decision needed`, `open question`, `to be decided`; or the words `TBD` or `TODO` in capitals only, so a spec about a to-do list is not caught. A label that marks an answered decision, `**Owner decision.**`, is not open (spec 017 assumption). |
| AC9 | An em dash | The character U+2014 anywhere in the file, each one at its line. |

### Which specs (AC2, AC12)

- `--base SHA`: the files under `specs/` named `NNN-*.md` that `git diff --name-only
  --diff-filter=AM SHA...HEAD` lists. The template and deleted specs are skipped. No spec in the
  diff gives exit 0 and "No spec changed in this PR."
- `--spec PATH`: that one file.

**Owner decision needed, see the PR:** a PR that edits an *older* spec (for example to set its
status to built, which every build PR does) "changes" it, so AC12 as written would check it, and
older specs have no plan-review line. Recommended: for a spec that exists at the base, report only
problems that are not already in the base version of that spec. A problem is matched by its kind
and its criterion or section, not its line number, so moved lines do not count as new. A spec the
PR adds is checked in full. This keeps AC12's intent: an older spec never fails a PR for problems
it already had.

## Changes

- `src/vidhi/core/spec_check.py` (new, core layer, pure): `Problem(line, what, fix)`,
  `find_problems(text) -> list[Problem]` with one small function per AC row above, and
  `new_problems(base_problems, problems)` for the recommended rule. It reuses `read_criteria`,
  `CRITERION` and the section helpers from `core/ac_coverage.py`; the criterion parser gains the
  line number of each bullet, so both checks read criteria the same way.
- `src/vidhi/services/spec_check.py` (new, services layer): finds the changed specs with
  `adapters/git.py` (`run_git`), reads each file and its base version (`git show`), and runs the
  core check.
- `src/vidhi/cli/spec_check.py` (new, cli layer): arguments, printing, exit codes; entry point
  `harness-spec-check` in `pyproject.toml`.
- `.github/workflows/test-guard.yml`: a "Spec check" step, `if: ${{ !cancelled() }}`, like "AC
  coverage". Every project already calls this workflow on every PR, so a project gets the check
  with its next harness version and changes nothing itself (AC2).
- `skills/spec/SKILL.md`, step 9: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-spec-check
  --spec specs/NNN-name.md` and open the PR only when it passes; on problems, fix and run again
  (AC1). Same line in `rules/roles/product-owner.md`.
- Docs: `docs/system/architecture.md` (three new modules), the technical design page, product
  page SPEC-39 to SPEC-41 built, spec 017 status, changelog.

## Checks

- C1 (AC1): the guard lets the product owner's step run `harness-spec-check`. The guard already
  allows `uvx --from <plugin> harness-...` (inferred from `core/guard.py`, to be confirmed by a
  test).
- C2 (AC2): a test reads the reusable workflow and finds the step with `!cancelled()`.
- C3 (AC3 to AC9): one test per problem kind, plus a spec with every kind at once (AC10), and the
  current spec 017, 018 and 019 files passing unchanged.
- C4 (AC12): a base with an older spec without the plan-review line, and a PR that only changes its
  status, passes; the same PR adding an em dash fails on that line only.
- C5: the parser change leaves every existing coverage test green.

## Non-behavioural criteria

- [ ] Lint, format, types, import-linter, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.
