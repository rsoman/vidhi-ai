# Build, test first

Plan approved by the owner, failing tests reviewed against the ACs, then code.

## Users

The project owner, who approves at the gates and merges; later, other approvers the project names.

## Journeys

- **Watch it built.** The engineer writes a technical plan, then failing tests for every AC. The lead engineer checks the tests against the ACs before any code, and the owner sees one table: AC, tests, verdict. Then the engineer writes the code. ([spec 002 journey 4](../../specs/002-harness-v1.md#journeys))
- **Coverage checked.** After the tests are written, and on every later push, a check names any criterion with no tagged scenario and any tag the spec does not have. ([spec 007 journeys](../../specs/007-ac-coverage-check.md#journeys))
- **Exclusions stay visible.** A criterion left out of the scenario check after the owner approved the spec is flagged in the coverage list with its reason, so it cannot slip through unseen. ([spec 016 journeys](../../specs/016-flag-excluded-criteria.md#journeys))
- **Approve the plan.** Before any test is written, the engineer posts the implementation plan; the lead engineer challenges it, the owner asks questions until satisfied and approves with `/approve-plan`, unless the spec said the change is small. The review then checks the code against that plan. ([spec 012 journeys](../../specs/012-plan-review-before-tests.md#journeys))

## Current criteria

| Id | Criterion | Source | Status |
|---|---|---|---|
| BUILD-1 | Nothing is built until the owner approves the ACs, and the design when screens change. | [spec 002 AC8](../../specs/002-harness-v1.md#acceptance-criteria) | built |
| BUILD-2 | Before any code, the engineer writes a technical plan and failing tests that cover every AC. A new architecture decision stops the work for the owner. | [spec 002 AC9](../../specs/002-harness-v1.md#acceptance-criteria) | built |
| BUILD-3 | Failing tests are checked automatically to fail for the right reason before anyone reviews them. | [spec 002 AC10](../../specs/002-harness-v1.md#acceptance-criteria) | built |
| BUILD-4 | The lead engineer reviews the tests against the ACs before any code and shows a coverage table per AC. | [spec 002 AC11](../../specs/002-harness-v1.md#acceptance-criteria) | built |
| BUILD-5 | Once reviewed, tests cannot be changed or deleted without the owner's permission; new tests may be added. A test the engineer thinks is wrong becomes a dispute for the owner. | [spec 002 AC12](../../specs/002-harness-v1.md#acceptance-criteria) | built |
| BUILD-6 | Code is committed in steps that name the ACs they deliver. A change over about 400 lines comes with a proposed split. | [spec 002 AC13](../../specs/002-harness-v1.md#acceptance-criteria) | built |
| BUILD-7 | After a test step, the spec's criteria are compared with the criterion tags on its scenarios; a criterion with no scenario, or a tag the spec does not have, fails the step and is named. | [spec 007 AC1, AC2, AC3](../../specs/007-ac-coverage-check.md#acceptance-criteria) | built |
| BUILD-8 | When coverage is complete, the PR shows each criterion with the number of scenarios tagged with it. | [spec 007 AC4](../../specs/007-ac-coverage-check.md#acceptance-criteria) | built |
| BUILD-9 | The same comparison runs on every push to a PR that delivers a spec, so a scenario removed or retagged later fails before merge. | [spec 007 AC5](../../specs/007-ac-coverage-check.md#acceptance-criteria) | built |
| BUILD-10 | A PR with no spec, an unknown spec, or a spec with no criteria fails the check, naming the spec it looked for. | [spec 007 AC6](../../specs/007-ac-coverage-check.md#acceptance-criteria) | built |
| BUILD-11 | Only tags on the delivered spec's scenarios count; mentions in prose and other specs' scenarios do not. | [spec 007 AC7, AC8](../../specs/007-ac-coverage-check.md#acceptance-criteria) | built |
| BUILD-12 | A criterion the spec marks as not testable by a scenario, with a reason, is listed as excluded instead of failing. | [spec 007 AC9](../../specs/007-ac-coverage-check.md#acceptance-criteria) | built |
| BUILD-13 | The check only reads, and says it proves a tag exists, not that the scenario tests the criterion. | [spec 007 AC10, AC11](../../specs/007-ac-coverage-check.md#acceptance-criteria) | built |
| BUILD-14 | After the ACs (and the design, for screen changes) are approved, the engineer writes the plan in its own step, with no tests or code; a new architecture decision still stops for the owner. | [spec 012 AC1, AC4, AC5](../../specs/012-plan-review-before-tests.md#acceptance-criteria) | built |
| BUILD-15 | The plan covers what the spec leaves open: parts changed, new types and functions, tests per AC, risks, rejected options; an AC with no planned test is named. | [spec 012 AC2, AC3](../../specs/012-plan-review-before-tests.md#acceptance-criteria) | built |
| BUILD-16 | The owner can comment on the plan as often as they want; the engineer answers each question and revises the plan, saying what changed. | [spec 012 AC6](../../specs/012-plan-review-before-tests.md#acceptance-criteria) | built |
| BUILD-17 | Tests wait for an approver's `/approve-plan`; approvals from anyone else are named as ignored. | [spec 012 AC7, AC8](../../specs/012-plan-review-before-tests.md#acceptance-criteria) | built |
| BUILD-18 | An approval counts for the latest plan before it; a revised plan needs a new approval; an approval with no plan counts for nothing. | [spec 012 AC9, AC10](../../specs/012-plan-review-before-tests.md#acceptance-criteria) | built |
| BUILD-19 | Each spec states whether it needs a plan review, approved with the ACs; one that does not say needs it. | [spec 012 AC11, AC12](../../specs/012-plan-review-before-tests.md#acceptance-criteria) | built |
| BUILD-20 | The review compares the code with the approved plan and raises unexplained differences as findings; plan changes during the build are made in the PR and raised for the owner. | [spec 012 AC13, AC14](../../specs/012-plan-review-before-tests.md#acceptance-criteria) | built |
| BUILD-21 | The plan approval is recorded on the PR and the walkthrough points to the approved plan. | [spec 012 AC15](../../specs/012-plan-review-before-tests.md#acceptance-criteria) | built |
| BUILD-22 | When a PR excludes a criterion from the scenario check that the base branch's spec did not exclude, or changes an exclusion's reason, the coverage list flags it and shows the reason (and the old one). An exclusion unchanged from the base branch, or in a spec the PR adds, has no flag. | [spec 016 AC1, AC2, AC3, AC4](../../specs/016-flag-excluded-criteria.md#acceptance-criteria) | built |
| BUILD-23 | The flag comes from comparing the base branch's spec with the PR's, cannot be written away in the spec, does not fail the check, appears wherever the coverage list does, and changes no file. | [spec 016 AC5, AC6, AC7, AC8](../../specs/016-flag-excluded-criteria.md#acceptance-criteria) | built |
| BUILD-24 | An approver's `/allow-test-change` or `/allow-protected-change` comment on an open PR runs the test guard again on the PR's latest commit, and the check shows the new result. | [spec 024 AC1, AC2](../../specs/024-allow-comments-rerun-the-test-guard.md#acceptance-criteria) | built |
| BUILD-25 | The same comment from anyone else, an edited comment, any other comment, and a comment on an issue or a closed PR run nothing. | [spec 024 AC3 to AC5](../../specs/024-allow-comments-rerun-the-test-guard.md#acceptance-criteria) | built |
| BUILD-26 | When the guard cannot be run again, the PR gets one comment saying so; the re-run works with the pipeline on or off and needs no change to the project's files; the health check names a missing pipeline file; pushes and labels run the guard as before. | [spec 024 AC6 to AC9](../../specs/024-allow-comments-rerun-the-test-guard.md#acceptance-criteria) | built |
| BUILD-27 | With the pipeline on, an approver's `/revise-plan` comment has the engineer answer it and revise the plan; while it is unanswered no plan approval counts; from anyone else, before a plan or after the tests it starts nothing and gets a reply. | [spec 043 AC1 to AC11](../../specs/043-revise-the-plan-by-comment.md#acceptance-criteria) | built |
| BUILD-28 | With the pipeline on, an approver's `/run-next` comment on a stopped feature's issue or PR runs its next step, reading the lines below as answers, after any earlier `block` has taken effect; it never passes a gate. | [spec 045 AC1 to AC5](../../specs/045-run-next-on-the-github-pipeline.md#acceptance-criteria) | built |
| BUILD-29 | `/run-next` that cannot start work (not an approver's, not the pipeline's, already running or queued, pipeline off) starts nothing and gets one reply saying why; after a halt it restarts the pipeline. | [spec 045 AC6 to AC11](../../specs/045-run-next-on-the-github-pipeline.md#acceptance-criteria) | built |
| BUILD-30 | vidhi-ai runs its own pipeline with the harness on its default branch, without a release, never with a PR's copy. | [spec 045 AC12](../../specs/045-run-next-on-the-github-pipeline.md#acceptance-criteria) | built |
| BUILD-31 | Before the owner is asked to approve a plan, the lead engineer challenges it: how it can fail, and whether a simpler approach removes the whole kind of problem. The engineer answers every finding. A spec marked as not needing a plan review skips this. | [spec 046 AC1 to AC6, AC8, AC9](../../specs/046-the-plan-is-challenged-before-approval.md#acceptance-criteria) | built |
| BUILD-32 | A plan approval posted before the challenge, or while a plan finding is open, does not count and gets a reply. Changes BUILD-17 and BUILD-18. | [spec 046 AC7](../../specs/046-the-plan-is-challenged-before-approval.md#acceptance-criteria) | built |
| BUILD-33 | Every numbered promise in a plan has a planned test or a reason why none is possible; the harness names the rest. Extends BUILD-15. | [spec 046 AC10](../../specs/046-the-plan-is-challenged-before-approval.md#acceptance-criteria) | built |
| BUILD-34 | Before pushing, the engineer posts a self-check: what else uses the change, and for each fixed finding the other forms of the example it tried. Without it the step is not finished. | [spec 048 AC1 to AC4](../../specs/048-the-engineer-checks-a-change-before-it-is-reviewed.md#acceptance-criteria) | built |
| BUILD-35 | The harness itself puts the latest failing test output on the PR and names Python code with no explanation before a reviewer sees it. | [spec 049 AC1 to AC3](../../specs/049-the-harness-does-the-paperwork.md#acceptance-criteria) | built |
| BUILD-36 | When review and QA are clean, the harness marks the product page rows of the feature or bug as built, changing nothing else and starting no new review. | [spec 049 AC4 to AC9](../../specs/049-the-harness-does-the-paperwork.md#acceptance-criteria) | built |
| BUILD-37 | A step is ok only when its result is on GitHub: the PR, the plan, the review with all its findings, or the walkthrough. Without it nothing carries on. | [spec 051 AC1 to AC3, AC12](../../specs/051-a-step-says-ok-only-when-its-result-is-there.md#acceptance-criteria) | built |
| BUILD-38 | When a step's result is missing, one comment says what is missing, what the team said last and how to carry on, and running it again goes on from the pushed work. | [spec 051 AC4 to AC7](../../specs/051-a-step-says-ok-only-when-its-result-is-there.md#acceptance-criteria) | built |
| BUILD-39 | When the team stops for the owner, one comment that starts "What you do now" lists each action in order, with the exact comment to write; it never asks for a harness command, a description edit or a label, except the one command that carries on a run on the owner's computer. | [spec 053 AC1 to AC4, AC9](../../specs/053-the-owner-is-told-what-to-do-next.md#acceptance-criteria) | built |
| BUILD-40 | Questions to the owner have plain numbers, a recommended answer and an example reply; answered ones are struck out and only the others are asked again. | [spec 053 AC5, AC6](../../specs/053-the-owner-is-told-what-to-do-next.md#acceptance-criteria) | built |
| BUILD-41 | A spec approval stands while only small findings are open and no criterion changes; a changed criterion is shown and approved again. | [spec 056 AC1 to AC3](../../specs/056-small-stops-settle-themselves.md#acceptance-criteria) | built |
| BUILD-42 | The team adds missing explanations of the code it added or changed without the owner: the engineer is sent back once, and only then is the owner asked. | [spec 056 AC4, AC5](../../specs/056-small-stops-settle-themselves.md#acceptance-criteria) | built |
| BUILD-48 | Before the first review, the engineer brings a PR that conflicts with the default branch up to date. | [spec 056 AC6](../../specs/056-small-stops-settle-themselves.md#acceptance-criteria) | planned |
| BUILD-43 | A test dispute names the tests and the change; `/allow-test-change` allows only their files and carries on by itself. Where a project runs no test guard, the reply says the permission is recorded. Tests taken over from the default branch do not count as changed. | [spec 056 AC7 to AC11](../../specs/056-small-stops-settle-themselves.md#acceptance-criteria) | built |
| BUILD-44 | Each pipeline run is named after its issue and step, with the same plain step names everywhere. | [spec 057 AC1, AC2, AC9](../../specs/057-the-owner-sees-which-step-runs.md#acceptance-criteria) | planned |
| BUILD-45 | One status comment on the issue and one on the PR show what runs now, what comes next and whether the owner is needed. | [spec 057 AC3 to AC8](../../specs/057-the-owner-sees-which-step-runs.md#acceptance-criteria) | planned |
| BUILD-46 | A finding that only the owner can decide goes to the owner at once, with one comment to let the change stand and one to have it undone, and uses no fix round. | [spec 056 AC12](../../specs/056-small-stops-settle-themselves.md#acceptance-criteria) | built |

## History

None yet.
