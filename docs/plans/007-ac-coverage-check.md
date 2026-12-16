# Plan 007: Every acceptance criterion has a tagged scenario, technical design

Technical plan for `specs/007-ac-coverage-check.md` (issue #25). The spec says what and why; this
plan says how. Tests are tagged `spec007_ACn`. No new decision record: the check is plain Python in
the existing package, with no new library.

This plan is a change record. The current design lives in `docs/system/`.

## Contract

### Which spec a PR delivers (AC6)

The spec file the PR adds or changes under `specs/`, read from git (`base...head`, the same
three-dot range the test guard uses). In the harness flow the spec and its code share one PR: the
tests gate reads `/approve-spec` on the PR the tests are written on.

1. exactly one added `specs/NNN-*.md` file: that spec;
2. else exactly one changed one: that spec;
3. none, or more than one at the same level: the check fails, saying it looked for a spec file
   under `specs/` in the PR and what it found.

`specs/_template.md` and files without a leading number are not specs. The PR body is not read on
purpose: an agent can edit it, but the guard keeps the engineer out of `specs/`.

By hand, `--spec <path>` names the spec; a path that does not exist fails, naming it.

### How a scenario names its spec (AC8)

A scenario belongs to spec NNN when the scenario itself, or its `Feature:` or `Rule:` line, carries
the tag `@spec-NNN` (the number compared as a number, so `@spec-7` is spec 007). Gherkin tags are
inherited from the feature and rule, so one tag on the feature line covers the whole file, and a
file can still hold scenarios of several specs. A scenario with no spec tag belongs to no spec.

### What counts as a criterion tag (AC3, AC7)

- Only tags on a `Scenario:`, `Example:`, `Scenario Outline:` or `Scenario Template:` line, and on
  that outline's `Examples:` blocks, count. `@ACn` on a `Feature:` or `Rule:` line does not count,
  nor does `AC3` in a comment, a description, a doc string or a scenario's name.
- `@ACn` (`n` digits) is a criterion tag. Any other tag that starts with `@AC` and a digit, in any
  case (`@ac3`, `@AC3a`), is a wrong tag, so a typo is named instead of being skipped.
- Only `*.feature` files tracked by git under the project's `[paths] tests` count.
- English Gherkin keywords only.

### Criteria and exclusions (AC2, AC9)

Criteria are the bullets `- **ACn** text` under the spec's `## Acceptance criteria` heading, until
the next heading of the same or a higher level. Indented lines continue a bullet. A criterion
mentioned anywhere else in the spec is not one. The same id twice fails the check, naming it.

A criterion is excluded when its text holds `Not testable by a scenario: <reason>` (any case,
emphasis allowed around the words). An empty reason does not exclude it. An excluded criterion
needs no scenario; its tags are still known tags.

### Results

`CoverageResult(passed, message)`. The message is Markdown, used as the PR comment, the CLI output
and the Actions job summary:

- passed: `AC coverage for spec NNN (<path>): every criterion has a tagged scenario.`, then a
  table `Criterion | Scenarios` with the count, or `excluded: <reason>` (AC4, AC9);
- failed: what is missing, each criterion with its text (AC2), each wrong tag with file, line,
  scenario name and tag (AC3), and a hint that only scenarios tagged `@spec-NNN` count;
- both end with the AC11 sentence: the check proves each criterion has a scenario tagged with it,
  and the test review judges whether each scenario really tests it.

### Where it runs

- `harness-step tests <pr>` (AC1): after a clean tests step, before the red check. The result is
  posted on the PR either way (AC4). A failure fails the step and the red check does not run: the
  engineer's next round adds the scenarios first, and the red check runs then.
- `harness-ac-coverage --pr N --base SHA` in the reusable `test-guard.yml` (AC5), a step after the
  test guard that runs even if an earlier step failed, so both results show. It checks a PR once
  its tests step has run: a `Scenarios:` commit in `base..head` or a trusted `tests` run record on
  the PR. Before that it passes, saying nothing is checked yet (a spec under review has no
  scenarios). It reads the working tree of the checkout.
- `harness-ac-coverage --spec <path>`: by hand, the same comparison for one spec.

Exit codes: 0 passed or not checked yet, 1 failed, 2 invalid settings or GitHub unreachable.

The check reads files and runs `git diff`, `git log` and `git ls-files` only (AC10).

## Changes

- `src/vidhi/coverage.py` (new): parsing the spec and the feature files, the comparison, the CLI.
- `src/vidhi/step.py`: `_coverage_check` before `_red_check` after a tests step.
- `pyproject.toml`: console script `harness-ac-coverage`.
- `.github/workflows/test-guard.yml`: the new step.
- Prompts: `skills/tests/SKILL.md`, `agents/engineer.md` and `rules/core/testing.md` tell the
  engineer to tag the feature with `@spec-NNN`; `skills/review-tests/SKILL.md` starts from the
  posted coverage list; `templates/spec.md` and `skills/spec/SKILL.md` describe the exclusion mark.
- Docs: `docs/product/build.md` BUILD-7 to BUILD-13 built, spec 007 status, system pages,
  changelog.
- `tests/bdd/test_red_check_feature.py`: the two scenarios that run `harness-step tests` now also
  commit a spec and a covering scenario, since the step checks coverage first. No assertion
  changes.

## Checks

- C1 (AC8): a project with spec 005 and spec 007 scenarios, both tagged `@AC1` to `@AC3`, is
  checked against each spec on its own.
- C2 (AC5): the CI check passes, unchecked, on a PR with no `Scenarios:` commit and no tests run
  record, and checks one that has either.
- C3 (AC10): a byte-for-byte snapshot of the working tree and `git status` are the same before and
  after a check.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.
