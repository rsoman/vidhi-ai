# Knowledge base

A project's product and system described as they are today, kept current by every PR.

## Users

Any stakeholder of the project: the owner, contributors, and people who never read the code.

## Journeys

- **Know the product.** Any stakeholder opens the knowledge base and reads, per capability, what the product does today and how the system delivers it, with links to the changes that shaped it. Each change updates it in the same PR, so it never falls behind. ([spec 002 journey 8](../../specs/002-harness-v1.md#journeys))
- **Describe a project that already has code.** The engineer runs and reads one area of the code, the product owner reads what is written about it, and the owner settles each gap between the two before the product pages are updated. ([spec 036 journeys](../../specs/036-describe-an-existing-project.md#journeys))

## Current criteria

| Id | Criterion | Source | Status |
|---|---|---|---|
| KB-1 | One place describes the whole product as it is today: for each capability, its purpose, journeys and current ACs, with links to the specs that changed it. It reads without the code. | [spec 002 AC38](../../specs/002-harness-v1.md#acceptance-criteria) | built |
| KB-2 | One place describes how the system is built today: architecture, main parts, data and decisions. The API reference and the map from each AC to its tests are generated from the code, never written by hand. | [spec 002 AC39](../../specs/002-harness-v1.md#acceptance-criteria) | planned |
| KB-3 | A spec change updates the product description, and a code change updates the system description, in the same PR. A PR that leaves either out of date cannot be marked ready. | [spec 002 AC40](../../specs/002-harness-v1.md#acceptance-criteria) | planned |
| KB-4 | All specs merged before v1.1 are folded into the product description once, and the owner approves the result. | [spec 002 AC41](../../specs/002-harness-v1.md#acceptance-criteria) | planned |
| KB-5 | The owner starts the step for one area; the engineer runs only the commands the owner agrees to and says what was run and what was only read. | [spec 036 AC1 to AC3](../../specs/036-describe-an-existing-project.md#acceptance-criteria) | planned |
| KB-6 | The product owner reports what is written without seeing the engineer's report, and the two are compared into a gap report. | [spec 036 AC4, AC5](../../specs/036-describe-an-existing-project.md#acceptance-criteria) | planned |
| KB-7 | The owner settles each gap as right, a bug or open; a bug is written as not yet working with a linked issue, and an open gap is stated nowhere. | [spec 036 AC6 to AC9](../../specs/036-describe-an-existing-project.md#acceptance-criteria) | planned |
| KB-8 | The result is one PR of product pages; a later run asks only about new or open gaps, and the setup command names the step when it finds code. | [spec 036 AC10 to AC12](../../specs/036-describe-an-existing-project.md#acceptance-criteria) | planned |
| KB-9 | The same step runs from GitHub: an approver's label starts it, gaps are settled in comments, and the code runs without command approval and without the project's secrets. | [spec 040 AC1 to AC12](../../specs/040-describe-an-existing-project-on-github.md#acceptance-criteria) | planned |
| KB-10 | Onboarding writes each existing behaviour as a page criterion, and a later spec that changes one names it. | [spec 041 AC1, AC11](../../specs/041-a-bug-can-break-a-product-page-criterion.md#acceptance-criteria) | planned |

## History

None yet.
