# Knowledge base

A project's product and system described as they are today, kept current by every PR.

## Users

Any stakeholder of the project: the owner, contributors, and people who never read the code.

## Journeys

- **Know the product.** Any stakeholder opens the knowledge base and reads, per capability, what the product does today and how the system delivers it, with links to the changes that shaped it. Each change updates it in the same PR, so it never falls behind. ([spec 002 journey 8](../../specs/002-harness-v1.md#journeys))

## Current criteria

| Id | Criterion | Source | Status |
|---|---|---|---|
| KB-1 | One place describes the whole product as it is today: for each capability, its purpose, journeys and current ACs, with links to the specs that changed it. It reads without the code. | [spec 002 AC38](../../specs/002-harness-v1.md#acceptance-criteria) | planned |
| KB-2 | One place describes how the system is built today: architecture, main parts, data and decisions. The API reference and the map from each AC to its tests are generated from the code, never written by hand. | [spec 002 AC39](../../specs/002-harness-v1.md#acceptance-criteria) | planned |
| KB-3 | A spec change updates the product description, and a code change updates the system description, in the same PR. A PR that leaves either out of date cannot be marked ready. | [spec 002 AC40](../../specs/002-harness-v1.md#acceptance-criteria) | planned |
| KB-4 | All specs merged before v1.1 are folded into the product description once, and the owner approves the result. | [spec 002 AC41](../../specs/002-harness-v1.md#acceptance-criteria) | planned |

## History

None yet.
