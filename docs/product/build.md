# Build, test first

Plan, failing tests reviewed against the ACs, then code.

## Users

The project owner, who approves at the gates and merges; later, other approvers the project names.

## Journeys

- **Watch it built.** The engineer writes a technical plan and failing tests for every AC. The lead engineer checks the tests against the ACs before any code, and the owner sees one table: AC, tests, verdict. Then the engineer writes the code. ([spec 002 journey 4](../../specs/002-harness-v1.md#journeys))
- **Coverage checked.** After the tests are written, and on every later push, a check names any criterion with no tagged scenario and any tag the spec does not have. ([spec 007 journeys](../../specs/007-ac-coverage-check.md#journeys))

## Current criteria

| Id | Criterion | Source | Status |
|---|---|---|---|
| BUILD-1 | Nothing is built until the owner approves the ACs, and the design when screens change. | [spec 002 AC8](../../specs/002-harness-v1.md#acceptance-criteria) | planned |
| BUILD-2 | Before any code, the engineer writes a technical plan and failing tests that cover every AC. A new architecture decision stops the work for the owner. | [spec 002 AC9](../../specs/002-harness-v1.md#acceptance-criteria) | planned |
| BUILD-3 | Failing tests are checked automatically to fail for the right reason before anyone reviews them. | [spec 002 AC10](../../specs/002-harness-v1.md#acceptance-criteria) | built |
| BUILD-4 | The lead engineer reviews the tests against the ACs before any code and shows a coverage table per AC. | [spec 002 AC11](../../specs/002-harness-v1.md#acceptance-criteria) | planned |
| BUILD-5 | Once reviewed, tests cannot be changed or deleted without the owner's permission; new tests may be added. A test the engineer thinks is wrong becomes a dispute for the owner. | [spec 002 AC12](../../specs/002-harness-v1.md#acceptance-criteria) | planned |
| BUILD-6 | Code is committed in steps that name the ACs they deliver. A change over about 400 lines comes with a proposed split. | [spec 002 AC13](../../specs/002-harness-v1.md#acceptance-criteria) | planned |
| BUILD-7 | After a test step, the spec's criteria are compared with the criterion tags on its scenarios; a criterion with no scenario, or a tag the spec does not have, fails the step and is named. | [spec 007 AC1, AC2, AC3](../../specs/007-ac-coverage-check.md#acceptance-criteria) | planned |
| BUILD-8 | When coverage is complete, the PR shows each criterion with the number of scenarios tagged with it. | [spec 007 AC4](../../specs/007-ac-coverage-check.md#acceptance-criteria) | planned |
| BUILD-9 | The same comparison runs on every push to a PR that delivers a spec, so a scenario removed or retagged later fails before merge. | [spec 007 AC5](../../specs/007-ac-coverage-check.md#acceptance-criteria) | planned |
| BUILD-10 | A PR with no spec, an unknown spec, or a spec with no criteria fails the check, naming the spec it looked for. | [spec 007 AC6](../../specs/007-ac-coverage-check.md#acceptance-criteria) | planned |
| BUILD-11 | Only tags on the delivered spec's scenarios count; mentions in prose and other specs' scenarios do not. | [spec 007 AC7, AC8](../../specs/007-ac-coverage-check.md#acceptance-criteria) | planned |
| BUILD-12 | A criterion the spec marks as not testable by a scenario, with a reason, is listed as excluded instead of failing. | [spec 007 AC9](../../specs/007-ac-coverage-check.md#acceptance-criteria) | planned |
| BUILD-13 | The check only reads, and says it proves a tag exists, not that the scenario tests the criterion. | [spec 007 AC10, AC11](../../specs/007-ac-coverage-check.md#acceptance-criteria) | planned |

## History

None yet.
