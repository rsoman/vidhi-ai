# Build, test first

Plan, failing tests reviewed against the ACs, then code.

## Current criteria

| Id | Criterion | Source | Status |
|---|---|---|---|
| BUILD-1 | Nothing is built until the owner approves the ACs, and the design when screens change. | spec 002 AC8 | planned |
| BUILD-2 | Before any code, the engineer writes a technical plan and failing tests that cover every AC. A new architecture decision stops the work for the owner. | spec 002 AC9 | planned |
| BUILD-3 | Failing tests are checked automatically to fail for the right reason before anyone reviews them. | spec 002 AC10 | planned |
| BUILD-4 | The lead engineer reviews the tests against the ACs before any code and shows a coverage table per AC. | spec 002 AC11 | planned |
| BUILD-5 | Once reviewed, tests cannot be changed or deleted without the owner's permission; new tests may be added. A test the engineer thinks is wrong becomes a dispute for the owner. | spec 002 AC12 | planned |
| BUILD-6 | Code is committed in steps that name the ACs they deliver. A change over about 400 lines comes with a proposed split. | spec 002 AC13 | planned |

## History

None yet.
