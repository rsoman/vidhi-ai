# 007: Every acceptance criterion has a tagged scenario

- **Status:** draft (awaiting the owner's approval of the ACs)
- **Owner:** Claude-generated
- **Phase:** v0.2.0 (milestone 1 on GitHub: everything before Vaikhari moves onto the harness)
- **Technical plan:** `docs/plans/007-ac-coverage-check.md` (written after the ACs are approved)
- **Source:** issue #25, spec 002 AC9 to AC11.

## Goal

A mechanical check proves that every acceptance criterion of a spec has at least one test
scenario tagged with it, and that no scenario is tagged with a criterion the spec does not have.
AC coverage then stops resting only on the lead engineer's judgement, which stays responsible for
whether each scenario really tests its criterion.

## Who it is for

- **The owner**, who approves ACs and wants each one tested without reading every scenario.
- **The lead engineer**, whose test review can start from a coverage list that is known to be
  complete.

## Out of scope

- Whether a scenario really tests its criterion. Only the lead engineer's review can judge that
  (spec 002 AC11), and it stays.
- Coverage of lines of code, which the project's own checks measure.
- Bug reproduction tests (spec 002 AC26): a bug's test names the AC it breaks, and that AC already
  has scenarios.

## Journeys

1. **Tests written.** After the engineer writes the scenarios and failing tests, the check compares
   the spec's criteria with the tags in the project's scenarios. When every criterion is covered and
   every tag is known, the step carries on to the red check and the test review, and the coverage is
   shown on the PR.
2. **A criterion is missed.** The check fails the step and names each criterion with no scenario.
   The engineer adds the missing scenarios before anyone reviews the tests.
3. **A wrong tag.** A scenario tagged with a criterion the spec does not have (a typo, or a number
   from an older version of the spec) fails the check, naming the scenario and the tag.
4. **Later changes.** On every later push to the PR, the project's checks run the same comparison,
   so a scenario deleted or retagged after the test review is caught before merge.

## Assumptions

- The engineer already tags each scenario with the criteria it covers (`@AC4`), as the harness asks
  today. This spec adds the check, not the habit.
- A scenario may cover more than one criterion, and a criterion may have many scenarios.

## Acceptance criteria

Sources: issue #25, spec 002 AC9 to AC11. Questions for the owner are marked **Owner decision**
with the recommended answer written into the AC.

- **AC1** After a test step, the harness compares the criteria of the spec the PR delivers with the
  criterion tags on the project's scenarios, before the red check runs. (issue #25 scope)
- **AC2** When a criterion has no tagged scenario, the step fails and names each such criterion with
  its text, so the engineer sees what is missing. (issue #25)
- **AC3** When a scenario carries a criterion tag the spec does not have, the step fails and names
  the scenario, where it is and the tag. (issue #25: typos and stale ids)
- **AC4** When every criterion is covered and every tag is known, the PR shows a short coverage
  list, each criterion with the number of scenarios tagged with it. (issue #25, so the owner sees it
  passed)
- **AC5** The project's checks run the same comparison on every push to a PR that delivers a spec, so a
  scenario removed or retagged later fails before merge, naming the criterion. (issue #25 scope:
  "in the test guard workflow")
- **AC6** A PR that names no spec, or names one the check cannot find, fails the check with a
  message saying which spec it looked for. A spec with no criteria fails the same way. (edge case)
- **AC7** The comparison only counts tags on scenarios. A criterion mentioned in a comment, a
  description or a scenario's name does not count. (edge case: coverage cannot be claimed in prose)
- **AC8** Only the scenarios of the spec the PR delivers count. A tag with the same number in another
  spec's scenarios neither covers nor breaks this spec's criteria. (edge case: every spec numbers its
  criteria from AC1)
- **AC9** **Owner decision.** A criterion the owner marks as not testable by a scenario, with a
  reason in the spec, is listed as excluded with that reason instead of failing the check. Without
  such a mark, every criterion needs a scenario. (edge case, recommended: some criteria, such as
  "the guide says...", are checked by review, not by a test)
- **AC10** The check only reads. It changes no file, test or tag. (spec 002 AC12: frozen tests)
- **AC11** The check passing is never shown as the criteria being tested. Its message says it proves
  each criterion has a tagged scenario, and that the test review judges whether each scenario tests
  it. (issue #25: "it proves only that a tag exists")

## Decisions

- Issue #25: a tag check, not a replacement for the lead engineer's review.
- **Owner decision needed on AC9.** Options: (a) a criterion can be marked "not testable by a
  scenario" with a reason in the spec, and is then excluded and listed (recommended, written in);
  (b) no exclusions: every criterion needs a scenario, and untestable ones are rewritten. (a) keeps
  the check honest about criteria that only review can verify, such as wording in a guide, and the
  owner sees each exclusion when approving the spec.
- **AC8 depends on how a project links scenarios to a spec.** Today scenarios name ACs only, so two
  specs' `@AC1` look the same. The plan decides how a scenario names its spec, for example one
  folder or one tag per spec, and that needs no owner decision unless it changes how specs are
  written.
