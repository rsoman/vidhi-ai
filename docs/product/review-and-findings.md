# Review, QA and findings

Independent review and QA, and a bounded loop for settling findings.

## Users

The project owner, who approves at the gates and merges; later, other approvers the project names.

## Journeys

- **Settle findings.** Review and QA report findings. The engineer fixes or rejects each with evidence. Rejections come to the owner, who upholds or dismisses them. The loop has a hard limit and stops early if it goes round in circles. ([spec 002 journey 5](../../specs/002-harness-v1.md#journeys))
- **Rule on a dispute.** The owner comments `/uphold R3` or `/dismiss R3` on the PR, optionally with a reason. The ruling applies before the next step runs, and the harness replies saying what changed. ([spec 006 journeys](../../specs/006-rule-on-disputes-by-comment.md#journeys))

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
| REV-10 | The owner can make a finding blocking with one command, for example one downgraded for low confidence or untouched code; nobody else can, and a resolved or dismissed finding cannot be revived this way. | [spec 002 AC42](../../specs/002-harness-v1.md#acceptance-criteria) | built |
| REV-28 | An approver rules on a disputed finding with a `/uphold <id>` comment (the finding stands and is fixed) or `/dismiss <id>` (the finding is closed). | [spec 006 AC1, AC2](../../specs/006-rule-on-disputes-by-comment.md#acceptance-criteria) | planned |
| REV-29 | Text after the id is kept as the owner's reason; one comment can rule on several ids, each applied or refused on its own. | [spec 006 AC3, AC4](../../specs/006-rule-on-disputes-by-comment.md#acceptance-criteria) | planned |
| REV-30 | A ruling from anyone who is not an approver, from the team's identity, or written by Claude in an approver's session changes nothing and gets a reply. | [spec 006 AC5](../../specs/006-rule-on-disputes-by-comment.md#acceptance-criteria) | planned |
| REV-31 | A ruling takes effect before the next step on the PR runs, or when the owner asks the harness to apply waiting commands, and gets one reply saying what changed. | [spec 006 AC6, AC7](../../specs/006-rule-on-disputes-by-comment.md#acceptance-criteria) | planned |
| REV-32 | A ruling on a finding that is not disputed, or on an unknown id, changes nothing; the reply gives the status or lists the open disputed ids. | [spec 006 AC8, AC9](../../specs/006-rule-on-disputes-by-comment.md#acceptance-criteria) | planned |
| REV-33 | Each ruling is applied once; editing it later changes nothing; of two waiting rulings on one finding, the earlier wins. | [spec 006 AC10, AC11](../../specs/006-rule-on-disputes-by-comment.md#acceptance-criteria) | planned |
| REV-34 | When the last dispute is ruled on, the PR stops showing as disputed; while one is open, the PR cannot be marked ready. | [spec 006 AC12](../../specs/006-rule-on-disputes-by-comment.md#acceptance-criteria) | planned |
| REV-35 | When the findings record cannot be read or saved, no ruling is applied or answered, and the step stops so they apply next time. | [spec 006 AC13](../../specs/006-rule-on-disputes-by-comment.md#acceptance-criteria) | planned |
| REV-36 | Rulings made by comment reach the metrics and the export as upheld and dismissed. | [spec 006 AC14](../../specs/006-rule-on-disputes-by-comment.md#acceptance-criteria) | planned |

## History

None yet.
