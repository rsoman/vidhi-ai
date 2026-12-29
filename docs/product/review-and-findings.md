# Review, QA and findings

Independent review and QA, and a bounded loop for settling findings.

## Users

The project owner, who approves at the gates and merges; later, other approvers the project names.

## Journeys

- **Settle findings.** Review and QA report findings. The engineer fixes or rejects each with evidence, small ones too; only the owner can put one off, with `/defer`. Rejections come to the owner, who upholds or dismisses them. The loop has a hard limit and stops early if it goes round in circles. ([spec 002 journey 5](../../specs/002-harness-v1.md#journeys))
- **Reviewed on GitHub.** A PR that is ready gets the independent review on its own, under the agent App's name. The owner asks for another look with the re-review label, and can switch automatic review off with one setting. ([spec 004 journeys](../../specs/004-review-on-github.md#journeys))
- **Rule on a dispute.** The owner comments `/uphold R3` or `/dismiss R3` on the PR, optionally with a reason. The ruling applies before the next step runs, and the harness replies saying what changed. ([spec 006 journeys](../../specs/006-rule-on-disputes-by-comment.md#journeys))
- **Review the whole codebase.** An approver starts an independent architecture review from the Actions tab. The lead engineer reads every source file against the architecture page, the rules and the decision records, and the report opens as an issue: verdict first, what each part is for, findings ranked with evidence, and what to keep. The owner turns any finding into its own issue with `/raise A2`. An approver starts a review whenever they want one; nothing reminds them. ([spec 014 journeys](../../specs/014-architecture-review.md#journeys))
- **Check a spec before approving it.** QA reviews each spec PR, the product owner answers the findings, and the owner approves once no blocking finding is open. ([spec 037 journeys](../../specs/037-qa-reviews-each-spec.md#journeys))

## Current criteria

| Id | Criterion | Source | Status |
|---|---|---|---|
| REV-1 | The lead engineer's review gives each finding an id and a confidence, lists at most 5 non-blocking findings, blocks a change that breaks an accepted decision record, and suggests a simpler design where one clearly exists. | [spec 002 AC14](../../specs/002-harness-v1.md#acceptance-criteria) | built |
| REV-2 | QA signs off each AC with evidence, tests likely failures beyond the spec with exact repros, and changes no file. | [spec 002 AC15](../../specs/002-harness-v1.md#acceptance-criteria) | built |
| REV-3 | Re-reviews and re-tests look only at what changed. A new finding on untouched code does not block unless it is a real bug or a security hole. | [spec 002 AC16](../../specs/002-harness-v1.md#acceptance-criteria) | built |
| REV-5 | Rejected findings go straight to the owner, who upholds or dismisses each. Accepted findings are fixed meanwhile; an open dispute stops the PR from being marked ready. | [spec 002 AC18](../../specs/002-harness-v1.md#acceptance-criteria) | built |
| REV-6 | A finding blocks only with evidence: one with no rule, AC or decision record cited, a bug claim with no repro, or low confidence is shown as non-blocking, with the reason. | [spec 002 AC19](../../specs/002-harness-v1.md#acceptance-criteria) | built |
| REV-7 | An accepted bug finding counts as fixed only when a test that failed before the fix passes after it. | [spec 002 AC20](../../specs/002-harness-v1.md#acceptance-criteria) | built |
| REV-8 | After two fix rounds, or earlier if a fix undoes an earlier fix or a fixed finding comes back, the loop stops and lists what is open. The owner can grant one more round at a time. | [spec 002 AC21](../../specs/002-harness-v1.md#acceptance-criteria) | built |
| REV-9 | All findings and their status are kept in one record on the PR that only the harness changes; an invalid change is refused. | [spec 002 AC22](../../specs/002-harness-v1.md#acceptance-criteria) | built |
| REV-10 | The owner can make a finding blocking with one command, for example one downgraded for low confidence or untouched code; nobody else can, and a resolved or dismissed finding cannot be revived this way. | [spec 002 AC42](../../specs/002-harness-v1.md#acceptance-criteria) | built |
| REV-11 | A review starts on its own when a PR is opened ready for review, when a draft is marked ready, and when the re-review label is added; not for drafts, new commits alone, or closed or merged PRs. | [spec 004 AC1](../../specs/004-review-on-github.md#acceptance-criteria) | built |
| REV-12 | Automatic review covers every PR in the project, built by the team or by a person. | [spec 004 AC2](../../specs/004-review-on-github.md#acceptance-criteria) | built |
| REV-13 | A second request for a PR under review waits for the running review, then runs; reviews of different PRs do not wait for each other. | [spec 004 AC3](../../specs/004-review-on-github.md#acceptance-criteria) | built |
| REV-14 | The re-review label is taken off when the review it asked for starts, so it can be added again. | [spec 004 AC4](../../specs/004-review-on-github.md#acceptance-criteria) | built |
| REV-15 | One project setting turns automatic review off and on; reviews by hand still run while it is off. | [spec 004 AC5](../../specs/004-review-on-github.md#acceptance-criteria) | built |
| REV-16 | A PR from a fork gets no review run and no Claude work, only a note saying why and what the owner can do. | [spec 004 AC6](../../specs/004-review-on-github.md#acceptance-criteria) | built |
| REV-17 | The re-review label starts a review only when a person adds it, never the agent App. | [spec 004 AC7](../../specs/004-review-on-github.md#acceptance-criteria) | built |
| REV-18 | A review on GitHub runs the same step, rules, safety limits, turn cap and model as one on the owner's computer, always through the harness's step runner. | [spec 004 AC8](../../specs/004-review-on-github.md#acceptance-criteria) | built |
| REV-19 | A review uses exactly the pinned harness version; mismatched pins refuse the review, naming each place and version. | [spec 004 AC9](../../specs/004-review-on-github.md#acceptance-criteria) | built |
| REV-20 | Everything the review posts shows under the agent App's name and never counts as an approval. | [spec 004 AC10](../../specs/004-review-on-github.md#acceptance-criteria) | built |
| REV-21 | The review can read the PR and post comments, findings and its run record; it cannot push, change files or labels (except the re-review label), approve or merge. | [spec 004 AC11](../../specs/004-review-on-github.md#acceptance-criteria) | built |
| REV-22 | A review that runs past its time limit or turn cap records no findings and leaves a note saying it did not finish and how to ask again. | [spec 004 AC12](../../specs/004-review-on-github.md#acceptance-criteria) | built |
| REV-23 | A review the harness refuses posts the reason as a note and runs no Claude work. | [spec 004 AC13](../../specs/004-review-on-github.md#acceptance-criteria) | built |
| REV-24 | A missing secret or setting fails the run before any Claude work, naming each one, never printing a value. | [spec 004 AC14](../../specs/004-review-on-github.md#acceptance-criteria) | built |
| REV-25 | When GitHub refuses the team's access or Claude refuses the token, the run says which failed and leaves recorded findings as they were. | [spec 004 AC15](../../specs/004-review-on-github.md#acceptance-criteria) | built |
| REV-26 | A project adds automatic review with one small caller file holding no review logic; the release adds its settings to the setup guide and upgrade notes. | [spec 004 AC16](../../specs/004-review-on-github.md#acceptance-criteria) | built |
| REV-27 | A review run on GitHub posts the same run record as a local run, saying it ran on GitHub with a link to the run. | [spec 004 AC17](../../specs/004-review-on-github.md#acceptance-criteria) | built |
| REV-28 | An approver rules on a disputed finding with a `/uphold <id>` comment (the finding stands and is fixed) or `/dismiss <id>` (the finding is closed). | [spec 006 AC1, AC2](../../specs/006-rule-on-disputes-by-comment.md#acceptance-criteria) | built |
| REV-29 | Text after the id is kept as the owner's reason; one comment can rule on several ids, each applied or refused on its own. | [spec 006 AC3, AC4](../../specs/006-rule-on-disputes-by-comment.md#acceptance-criteria) | built |
| REV-30 | A ruling from anyone who is not an approver, from the agent App, or written by Claude in an approver's session changes nothing and gets a reply. | [spec 006 AC5](../../specs/006-rule-on-disputes-by-comment.md#acceptance-criteria) | built |
| REV-31 | A ruling takes effect before the next step on the PR runs, or when the owner asks the harness to apply waiting commands, and gets one reply saying what changed. | [spec 006 AC6, AC7](../../specs/006-rule-on-disputes-by-comment.md#acceptance-criteria) | built |
| REV-33 | Each ruling is applied once; editing it later changes nothing; of several waiting rulings on one finding, the latest wins and the others get a reply. | [spec 006 AC10, AC11](../../specs/006-rule-on-disputes-by-comment.md#acceptance-criteria) | built |
| REV-34 | When the last dispute is ruled on, the PR stops showing as disputed; while one is open, the harness itself refuses to mark the PR ready. | [spec 006 AC12](../../specs/006-rule-on-disputes-by-comment.md#acceptance-criteria) | built |
| REV-35 | When the findings record cannot be read or saved, no ruling is applied or answered, and the step stops so they apply next time. | [spec 006 AC13](../../specs/006-rule-on-disputes-by-comment.md#acceptance-criteria) | built |
| REV-36 | Rulings made by comment reach the metrics and the export as upheld and dismissed. | [spec 006 AC14](../../specs/006-rule-on-disputes-by-comment.md#acceptance-criteria) | built |
| REV-37 | All rulings waiting when the next step runs are applied together and their upheld findings fixed in one round; no fix round starts while a dispute is still open. | [spec 006 AC15](../../specs/006-rule-on-disputes-by-comment.md#acceptance-criteria) | built |
| REV-38 | An approver can start an independent architecture review of the whole codebase at any time; anyone else is refused. | [spec 014 AC1, AC2](../../specs/014-architecture-review.md#acceptance-criteria) | built |
| REV-39 | The review changes nothing in the project; its only outputs are a report and the issues the owner asks for. | [spec 014 AC3](../../specs/014-architecture-review.md#acceptance-criteria) | built |
| REV-40 | The owner is reminded once that a review is due after 10 merged pull requests (the project can change the number) or before a release with no review since the last one. | [spec 014 AC4](../../specs/014-architecture-review.md#acceptance-criteria) | removed by spec 033 |
| REV-41 | The review checks every source file against the architecture page, the rules and the accepted decision records, reads the project's own check results, and says which parts it did not read when it could not read them all; a missing architecture page is the first finding, with a draft. | [spec 014 AC5 to AC8](../../specs/014-architecture-review.md#acceptance-criteria) | built |
| REV-42 | The report gives a verdict first, what each part of the code is for and its layer, the findings ranked biggest first with evidence, rule and rough cost, and what to keep. | [spec 014 AC9 to AC12](../../specs/014-architecture-review.md#acceptance-criteria) | built |
| REV-43 | From the second review on, the report says which earlier findings are fixed, still open or new; the owner turns any finding into its own linked issue in one step. | [spec 014 AC13, AC15](../../specs/014-architecture-review.md#acceptance-criteria) | built |
| REV-44 | The review is advice and blocks no merge or release; it leaves a run record, and a review that did not finish says so instead of posting a partial report. | [spec 014 AC14, AC16, AC17](../../specs/014-architecture-review.md#acceptance-criteria) | built |
| REV-45 | When a review run does not finish, the owner's rulings and blocks applied at its start stay in the findings record and their replies stay true; the run's own findings are still left out. | [spec 022 AC1 to AC4](../../specs/022-rulings-survive-an-unfinished-review.md#acceptance-criteria) | built |
| REV-46 | When waiting decisions cannot be applied, the review does not start and says why; each decision is applied once. | [spec 022 AC5, AC6](../../specs/022-rulings-survive-an-unfinished-review.md#acceptance-criteria) | built |
| REV-47 | The report names the files the review read, or says all were read; the published report shows the count and the files not read, as the harness works them out; a report that claims a file it could not have read, or a mixed value other than yes or no, is refused with each problem on its own line. | [spec 030 AC1 to AC6](../../specs/030-architecture-report-names-what-was-read.md#acceptance-criteria) | built |
| REV-48 | The review reads every source file by splitting them across helpers that each read a group and return notes with evidence; the lead writes one report, the files of a helper that did not finish are reported as not read, and the run record includes the helpers' cost. | [spec 031 AC1 to AC6](../../specs/031-architecture-review-reads-every-file.md#acceptance-criteria) | built |
| REV-49 | A report the harness refuses stays readable on the closed issue, under the reasons and a heading saying it was refused; it is made safe to show, never counts as an earlier report and its findings cannot be raised. | [spec 032 AC1 to AC4](../../specs/032-refused-report-stays-readable.md#acceptance-criteria) | built |
| REV-50 | A verdict longer than one or two sentences is a note on the published report, not a refusal; the reviewer is told the limit. | [spec 032 AC5, AC6](../../specs/032-refused-report-stays-readable.md#acceptance-criteria) | built |
| REV-51 | The architecture review starts only when an approver starts it (and on report comments, for `/raise`); no reminder is posted after merges or before a release, and a public repository needs no Actions policy for it; an old reminder setting is ignored and named by the health check. | [spec 033 AC1 to AC6](../../specs/033-architecture-review-runs-only-by-hand.md#acceptance-criteria) | built |
| REV-52 | A spec PR, draft or ready, gets QA's spec review in place of the lead engineer's, in the pipeline before the approval is asked for. Narrows REV-11 and REV-12 for spec PRs. | [spec 037 AC1 to AC3](../../specs/037-qa-reviews-each-spec.md#acceptance-criteria) | built |
| REV-53 | QA checks the spec against every spec and product page, its size and focus, and each criterion, and changes no file. | [spec 037 AC4 to AC7](../../specs/037-qa-reviews-each-spec.md#acceptance-criteria) | built |
| REV-54 | The product owner answers each finding; a spec approval does not count while a blocking one is open; a later review looks only at what changed, and an unfinished one records nothing. | [spec 037 AC8 to AC11](../../specs/037-qa-reviews-each-spec.md#acceptance-criteria) | built |
| REV-55 | QA starts only when the lead engineer's review of the current code has no open finding, and a change made after QA is reviewed before QA looks again. | [spec 048 AC5, AC6](../../specs/048-the-engineer-checks-a-change-before-it-is-reviewed.md#acceptance-criteria) | built |
| REV-56 | QA's findings on a spec have ids that start with S and those on the code ids that start with D; older Q ids still work. | [spec 053 AC7, AC8](../../specs/053-the-owner-is-told-what-to-do-next.md#acceptance-criteria) | built |
| REV-57 | A spec finding that was accepted and not closed goes back to the product owner, and the owner can dismiss it when that did not help. | [spec 053 AC10, AC11](../../specs/053-the-owner-is-told-what-to-do-next.md#acceptance-criteria) | built |
| REV-58 | A PR is marked ready only when every finding is fixed, dismissed by the owner or put off by the owner, small ones included. | [spec 055 AC1 to AC3](../../specs/055-every-finding-is-fixed-before-the-merge.md#acceptance-criteria) | built |
| REV-59 | Only an approver's `/defer <id>` puts a finding off, and the harness creates its issue. | [spec 055 AC4 to AC6](../../specs/055-every-finding-is-fixed-before-the-merge.md#acceptance-criteria) | built |
| REV-60 | Each later review closes the findings it sees fixed, also those fixed by hand; when the rounds are used up the owner is told what is left and can answer below `/fix`. | [spec 055 AC7 to AC9](../../specs/055-every-finding-is-fixed-before-the-merge.md#acceptance-criteria) | built |
| REV-61 | A ruling on a finding that is not disputed, or on an unknown id, changes nothing and the reply gives the status or lists the open disputed ids, except that an approver's `/dismiss` closes any plan finding that is not closed. | [spec 068 AC4](../../specs/068-an-approval-holds-and-every-plan-stop-has-a-way-out.md#acceptance-criteria) | planned |
| REV-62 | At a round limit, each `/fix` allows one more run that starts after the comment. Changes REV-8. | [spec 068 AC7](../../specs/068-an-approval-holds-and-every-plan-stop-has-a-way-out.md#acceptance-criteria) | planned |

In a public repository, GitHub runs the automatic review (REV-11, REV-12) only after the owner
allows the review's workflow in the repository's Actions settings; the setup guide says how. A
private repository needs nothing more.

## History

| Id | Former wording | Source | Replaced by | When |
|---|---|---|---|---|
| REV-4 | The engineer answers every finding: accept, defer (non-blocking only, with a follow-up issue), or reject with evidence. | [spec 002 AC17](../../specs/002-harness-v1.md#acceptance-criteria) | REV-58 and REV-59 (every finding is fixed; only the owner puts one off) | spec 055, approved 2026-12-23 |
| REV-32 | A ruling on a finding that is not disputed, or on an unknown id, changes nothing; the reply gives the status and points to a new issue, or lists the open disputed ids. | [spec 006 AC8, AC9](../../specs/006-rule-on-disputes-by-comment.md#acceptance-criteria) | REV-61 | spec 068 |
