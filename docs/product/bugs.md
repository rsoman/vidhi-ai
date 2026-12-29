# Bugs

Bugs tied to the AC they break, reproduced by a failing test, then fixed.

## Users

The project owner, who approves at the gates and merges; later, other approvers the project names.

## Journeys

- **Report a bug.** The bug is tied to the AC it breaks, reproduced by a failing test, then fixed like a feature. A bug that breaks no AC is a missing requirement and goes back to the spec. ([spec 002 journey 7](../../specs/002-harness-v1.md#journeys))

## Current criteria

| Id | Criterion | Source | Status |
|---|---|---|---|
| BUG-1 | A bug report is first tied to the spec and AC it breaks; one that breaks no AC goes back to the product owner as a spec change. | [spec 002 AC25](../../specs/002-harness-v1.md#acceptance-criteria) | built |
| BUG-2 | A bug is reproduced by a failing test, checked by the lead engineer, before any fix. It then goes through review, QA and merge like a feature. | [spec 002 AC26](../../specs/002-harness-v1.md#acceptance-criteria) | built |
| BUG-3 | Bug-check findings from any round are triaged by the pipeline on its own; findings still open after triage stop at the same gate as after a test review. | [spec 023 AC1 to AC3](../../specs/023-bug-check-findings-are-triaged.md#acceptance-criteria) | built |
| BUG-4 | A clean bug check, the bug-check round cap and feature PRs behave as before. | [spec 023 AC4 to AC6](../../specs/023-bug-check-findings-are-triaged.md#acceptance-criteria) | built |
| BUG-5 | A bug is tied to a spec AC or a page criterion, both named where one comes from the other; one that breaks neither goes back to the product owner. Changes BUG-1. | [spec 041 AC2 to AC4](../../specs/041-a-bug-can-break-a-product-page-criterion.md#acceptance-criteria) | built |
| BUG-6 | Only a page criterion already on the default branch counts, including one marked not yet working with a bug issue; one never built does not. | [spec 041 AC5 to AC7](../../specs/041-a-bug-can-break-a-product-page-criterion.md#acceptance-criteria) | built |
| BUG-7 | A bug PR tied to a page criterion needs no spec, is reviewed against that criterion, and the merged fix shows it as built. | [spec 041 AC8 to AC10](../../specs/041-a-bug-can-break-a-product-page-criterion.md#acceptance-criteria) | built |
| BUG-8 | Triage says the simplest fix for the whole kind of problem and how that fix can fail, before a test is written. Extends BUG-5. | [spec 046 AC11](../../specs/046-the-plan-is-challenged-before-approval.md#acceptance-criteria) | built |
| BUG-9 | When an approved spec or plan already accepted the behaviour as a risk, triage quotes it and asks the owner before any work is done. | [spec 046 AC12](../../specs/046-the-plan-is-challenged-before-approval.md#acceptance-criteria) | built |
| BUG-10 | A PR that fixes several bugs marks as built every row whose bugs it all has a closing line for; another such row stays and a comment names the other bugs. | [spec 069 AC8](../../specs/069-one-rule-for-a-prs-issue.md#acceptance-criteria) | planned |

## History

None yet.
