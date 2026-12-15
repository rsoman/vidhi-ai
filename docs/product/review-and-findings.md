# Review, QA and findings

Independent review and QA, and a bounded loop for settling findings.

## Users

The project owner, who approves at the gates and merges; later, other approvers the project names.

## Journeys

- **Settle findings.** Review and QA report findings. The engineer fixes or rejects each with evidence. Rejections come to the owner, who upholds or dismisses them. The loop has a hard limit and stops early if it goes round in circles. ([spec 002 journey 5](../../specs/002-harness-v1.md#journeys))
- **Reviewed on GitHub.** A PR that is ready gets the independent review on its own, under the team's identity. The owner asks for another look with the re-review label, and can switch automatic review off with one setting. ([spec 004 journeys](../../specs/004-review-on-github.md#journeys))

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
| REV-11 | A review starts on its own when a PR is opened ready for review, when a draft is marked ready, and when the re-review label is added; not for drafts, new commits alone, or closed or merged PRs. | [spec 004 AC1](../../specs/004-review-on-github.md#acceptance-criteria) | planned |
| REV-12 | Automatic review covers every PR in the project, built by the team or by a person. | [spec 004 AC2](../../specs/004-review-on-github.md#acceptance-criteria) | planned |
| REV-13 | A second request for a PR under review waits for the running review, then runs; reviews of different PRs do not wait for each other. | [spec 004 AC3](../../specs/004-review-on-github.md#acceptance-criteria) | planned |
| REV-14 | The re-review label is taken off when the review it asked for starts, so it can be added again. | [spec 004 AC4](../../specs/004-review-on-github.md#acceptance-criteria) | planned |
| REV-15 | One project setting turns automatic review off and on; reviews by hand still run while it is off. | [spec 004 AC5](../../specs/004-review-on-github.md#acceptance-criteria) | planned |
| REV-16 | A PR from a fork gets no review run and no Claude work, only a note saying why and what the owner can do. | [spec 004 AC6](../../specs/004-review-on-github.md#acceptance-criteria) | planned |
| REV-17 | The re-review label starts a review only when a person adds it, never the team's own identity. | [spec 004 AC7](../../specs/004-review-on-github.md#acceptance-criteria) | planned |
| REV-18 | A review on GitHub runs the same step, rules, safety limits, turn cap and model as one on the owner's computer, always through the harness's step runner. | [spec 004 AC8](../../specs/004-review-on-github.md#acceptance-criteria) | planned |
| REV-19 | A review uses exactly the pinned harness version; mismatched pins refuse the review, naming each place and version. | [spec 004 AC9](../../specs/004-review-on-github.md#acceptance-criteria) | planned |
| REV-20 | Everything the review posts shows under the team's identity and never counts as an approval. | [spec 004 AC10](../../specs/004-review-on-github.md#acceptance-criteria) | planned |
| REV-21 | The review can read the PR and post comments, findings and its run record; it cannot push, change files or labels (except the re-review label), approve or merge. | [spec 004 AC11](../../specs/004-review-on-github.md#acceptance-criteria) | planned |
| REV-22 | A review that runs past its time limit or turn cap records no findings and leaves a note saying it did not finish and how to ask again. | [spec 004 AC12](../../specs/004-review-on-github.md#acceptance-criteria) | planned |
| REV-23 | A review the harness refuses posts the reason as a note and runs no Claude work. | [spec 004 AC13](../../specs/004-review-on-github.md#acceptance-criteria) | planned |
| REV-24 | A missing secret or setting fails the run before any Claude work, naming each one, never printing a value. | [spec 004 AC14](../../specs/004-review-on-github.md#acceptance-criteria) | planned |
| REV-25 | When GitHub refuses the team's access or Claude refuses the token, the run says which failed and leaves recorded findings as they were. | [spec 004 AC15](../../specs/004-review-on-github.md#acceptance-criteria) | planned |
| REV-26 | A project adds automatic review with one small caller file holding no review logic; the release adds its settings to the setup guide and upgrade notes. | [spec 004 AC16](../../specs/004-review-on-github.md#acceptance-criteria) | planned |
| REV-27 | A review run on GitHub posts the same run record as a local run, saying it ran on GitHub with a link to the run. | [spec 004 AC17](../../specs/004-review-on-github.md#acceptance-criteria) | planned |

## History

None yet.
