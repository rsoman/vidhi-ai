# Review, QA and findings

Independent review and QA, and a bounded loop for settling findings.

## Users

The project owner, who approves at the gates and merges; later, other approvers the project names.

## Journeys

- **Settle findings.** Review and QA report findings. The engineer fixes or rejects each with evidence. Rejections come to the owner, who upholds or dismisses them. The loop has a hard limit and stops early if it goes round in circles. ([spec 002 journey 5](../../specs/002-harness-v1.md#journeys))

## Current criteria

| Id | Criterion | Source | Status |
|---|---|---|---|
| REV-1 | The lead engineer's review gives each finding an id and a confidence, lists at most 5 non-blocking findings, blocks a change that breaks an accepted decision record, and suggests a simpler design where one clearly exists. | [spec 002 AC14](../../specs/002-harness-v1.md#acceptance-criteria) | planned |
| REV-2 | QA signs off each AC with evidence, tests likely failures beyond the spec with exact repros, and changes no file. | [spec 002 AC15](../../specs/002-harness-v1.md#acceptance-criteria) | planned |
| REV-3 | Re-reviews and re-tests look only at what changed. A new finding on untouched code does not block unless it is a real bug or a security hole. | [spec 002 AC16](../../specs/002-harness-v1.md#acceptance-criteria) | planned |
| REV-4 | The engineer answers every finding: accept, defer (non-blocking only, with a follow-up issue), or reject with evidence. | [spec 002 AC17](../../specs/002-harness-v1.md#acceptance-criteria) | planned |
| REV-5 | Rejected findings go straight to the owner, who upholds or dismisses each. Accepted findings are fixed meanwhile; an open dispute stops the PR from being marked ready. | [spec 002 AC18](../../specs/002-harness-v1.md#acceptance-criteria) | planned |
| REV-6 | A finding blocks only with evidence: one with no rule, AC or decision record cited, a bug claim with no repro, or low confidence is shown as non-blocking, with the reason. | [spec 002 AC19](../../specs/002-harness-v1.md#acceptance-criteria) | planned |
| REV-7 | An accepted bug finding counts as fixed only when a test that failed before the fix passes after it. | [spec 002 AC20](../../specs/002-harness-v1.md#acceptance-criteria) | planned |
| REV-8 | After two fix rounds, or earlier if a fix undoes an earlier fix or a fixed finding comes back, the loop stops and lists what is open. The owner can grant one more round at a time. | [spec 002 AC21](../../specs/002-harness-v1.md#acceptance-criteria) | planned |
| REV-9 | All findings and their status are kept in one record on the PR that only the harness changes; an invalid change is refused. | [spec 002 AC22](../../specs/002-harness-v1.md#acceptance-criteria) | planned |
| REV-10 | The owner can make a finding blocking with one command, for example one downgraded for low confidence or untouched code; nobody else can, and a resolved or dismissed finding cannot be revived this way. | [spec 002 AC42](../../specs/002-harness-v1.md#acceptance-criteria) | planned |

## History

None yet.
