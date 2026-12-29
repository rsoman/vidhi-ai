# Plan 069: One rule decides which issue a pull request belongs to

Technical plan for `specs/069-one-rule-for-a-prs-issue.md` (#294).

## The problem

The harness answers "which issue does this PR belong to?" with three different rules, not two as
the issue says.

| Who asks | Where it is | Which line counts | Which issue wins | Examples in code |
|---|---|---|---|---|
| Pipeline, page status, messages | `adapters/github_rest.py`, `issue_closed_by` and `pulls_closing` | starts a line | first line (one way), any line (the other way) | counted |
| Ticket totals | `adapters/github_files.py`, `closing_numbers` and `services/ticket_totals.py` | starts a line | lowest number that is an issue | ignored |
| Weekly metrics and export | `core/question_counts.py`, `issue_named` | anywhere, also mid sentence | first mention | counted |

Example: a description with `Closes #9` and, below it, `Closes #7`. The pipeline works on 9, the
totals count it under 7.

How often this happens today: I ran the three rules over all 173 PR descriptions of this repository
on 2026-12-29. Only one has several closing lines. The rules disagree on 5 PRs (44, 140, 146, 162,
179), all because the closing words sit mid sentence, which only the weekly metrics read. In four
the author meant it ("... approved in the thread). Closes #177"). In PR 140 it is a quote of what a
later PR will say, and GitHub closed #133 by mistake.

## How it works

Two questions are kept apart, and each gets one answer.

- **Which issues does this PR close?** (a fact read from the description)
- **Which issue does this PR belong to?** (the rule: the lowest of those)

1. The description is read as Markdown. A closing line counts when it starts a line or a list item
   and is not inside code or a comment. This is today's totals reader, unchanged.
2. The numbers that are issues GitHub has are kept, lowest first. A number that is a PR or does not
   exist is skipped. These are the issues the PR closes.
3. The PR belongs to the first of them. Everything that works on a PR or counts it uses that one.
4. "Which PRs close issue 9?" lists every PR with a real closing line for 9. Some may belong to a
   lower issue. Such a PR is called **shared** below.
5. A shared open PR stops work on issue 9, because the team would otherwise start a second spec
   for work that already has a PR: "PR #12 also closes #7, so it is worked on under #7. Change the
   description of PR #12 so that it closes only one of them."

```mermaid
flowchart TD
  D[PR description] --> R[Closing lines,<br/>examples left out]
  R --> I[Issues it closes,<br/>lowest first]
  I --> O[Belongs to the first:<br/>pipeline, totals, metrics,<br/>messages]
  I --> A[All of them:<br/>page status bug rows]
  S[Work on issue 9] --> Q{Own open PR?}
  Q -- yes --> P[Carry on with it]
  Q -- no --> H{Shared open PR?}
  H -- yes --> T[Stop and say why]
  H -- no --> B[As today]
```

## Approaches

### Who reads the description

| Approach | For | Against and impact |
|---|---|---|
| A. The harness reads it, with the totals reader for everyone | Already built and tested for the layouts in `test_ticket_totals.py`. Works for stacked PRs. Both directions (PR to issue, issue to PRs) come from the same code | Our rule stays narrower than GitHub's: GitHub closes an issue for a mid sentence "fixes #12", the harness does not link it. Weekly metrics lose the issue link on 4 old PRs of this repository |
| B. Ask GitHub (`closingIssuesReferences`) | No parser of our own. Agrees with what a merge closes | GitHub ignores closing words when the PR does not target the default branch ([GitHub docs](https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/linking-a-pull-request-to-an-issue)), so stacked PRs would belong to no issue. It also includes issues linked by hand in the sidebar, which the description does not show. The other direction needs a second GraphQL query (inferred, not tried) |
| C. Fix only the pipeline to take the lowest number | Smallest diff | The pipeline still counts examples in code, so the second "Done when" box of the issue stays open. Three readers remain and can drift again |

### What issue 9 gets when PR 12 closes 7 and 9

| Approach | For | Against and impact |
|---|---|---|
| A. PR 12 is not listed for 9 at all | One list, no special case | The team starts a second spec and PR for 9. The `ai:pipeline` label can stay on PR 12 for good, because the clean-up for 9 no longer sees it, so the automatic review skips it |
| B. PR 12 is listed for 9 but marked as 7's; work on 9 stops and says why | No duplicate work, clean-up still reaches the PR, the owner sees the reason | A few callers must ask for "own PRs only"; one small module holds that question |
| C. Let the pipeline act from any closing line | No behaviour change in the pipeline | A run on 9 pushes to PR 12, and the owner's `/approve-spec` on it queues 7. This is the disagreement the issue asks to remove |

## The choice

A for the reader, B for the shared PR.

What is given up:

- A closing word mid sentence links nothing, although GitHub closes that issue on merge. The team's
  own skills already write `Closes #<issue>` on its own line.
- A person who adds `Closes #7` to the PR of running feature 9 moves the PR to 7. Feature 9 stops
  with the message above and does not carry on by itself.
- "Lowest number" is arbitrary. A PR with `Closes #3` (an old, closed issue) and `Closes #9`
  belongs to 3. The totals already do this today (spec 067 AC4). Choosing the lowest open issue
  instead would change the answer after a merge closes it.

## Design

| Part | Its one job |
|---|---|
| `adapters/github_files.py` | The one reader of closing lines, "which of these are issues, lowest first", and which listed PRs have a closing line for an issue |
| `adapters/github_rest.py` | `issues_closed(pr)` (all, lowest first), `issues_in(description)` (the same for a text already read), `issue_closed_by(pr)` (the first of them), `pulls_closing(issue)` (every PR with a real closing line for it) |
| `services/issue_prs.py` (new) | Splits the PRs of an issue into own and shared, leaving out forks, and words the stop. The only place that knows what "shared" means |
| `services/pipeline_plan.py` | Plans with own PRs only; with no own open PR, a shared one stops the plan before "Its PR is closed" is considered |
| `services/around_step.py`, `pass_gates` | The same stop for the `spec`, `bug` and `bug-repro` steps, before Claude runs, so it also holds on the owner's computer. It runs before the early return for steps on an issue |

Who asks what:

| Caller | Asks for |
|---|---|
| Planner, status comment (`open_pr`), message after a local run (`tell_owner`) | Own PRs |
| Taking the pipeline label off (`_hand_back`, `_free`), applying waiting owner commands, the step result check | Every PR that closes the issue, as today |
| Ticket totals | PRs that close the root, kept when they belong to it |
| Page status | All issues the PR closes: "which bugs does this fix" is not "whose ticket is this" |
| Metrics and export | The one issue the PR belongs to |

Repeated logic goes away: two regular expressions for closing lines become one, and
`closing_lines`, `closers` and `ClosingLines` (only the totals used them) are removed. A second
closing form (for example `owner/repo#12`) is one change in the reader. No new core module: the
rule is one `sorted` call beside the reader, where the totals reader already lives.

## What could break it

| Change | What breaks | How likely, and known from | Answer |
|---|---|---|---|
| Someone writes "This closes #12." mid sentence | The harness links nothing, GitHub still closes 12 | Happened 4 times here (measured above), none on a team step's PR (inferred from their wording) | Accepted. Reading mid sentence would link quotes, as PR 140 did |
| A team PR body gets a second, lower closing line | The work moves to that issue | Very low | The stop says so and names the PR |
| Very many PRs, and `pulls_closing` runs several times per step | Parsing every description as Markdown would be slow | Certain without care | The cheap `#<number>` text check before parsing stays (tested today) |
| Closing lines that name another repository | Not linked | Low, unchanged from today | Not built |
| `github_rest.py` (298) and `services/pipeline.py` (295) are near the 300 line limit | The file size test fails | Likely if code is only added | The logic sits in `github_files.py` and `issue_prs.py`; removed methods make room |

## Promises

1. There is one reader of closing lines, in `adapters/github_files.py`. No other expression for
   closing words stays in `src/`.
2. `issues_closed(number)` gives the closed numbers that are issues, lowest first, and nothing for
   an issue, a missing number or a PR that closes none. Any other failed read is an error.
3. `issue_closed_by(number)` gives the first of promise 2, or nothing.
4. `pulls_closing(issue)` gives every PR with a real closing line for the issue.
5. The ticket totals use promises 3 and 4 and show the same result as today.
6. The weekly metrics and the export use the rule of promise 3 on the description they already
   have, without reading the PR again.
7. An open PR of this repository that is shared stops work on the issue when the issue has no open
   PR of its own: in the GitHub pipeline, also when an earlier PR of the issue is closed or merged,
   and in the `spec`, `bug` and `bug-repro` steps before Claude runs. A closed, merged or fork PR
   does not stop it.
8. An approver's `/run-next` or gate comment on a shared PR gets the same message when the PR's
   own issue is not the pipeline's and another issue it closes is. Anyone else's comment gets what
   it gets today (spec 011 AC4).
9. The message after a step and the status comment are never put on a shared PR for issue 9.
10. A page row "not yet working (#n)" is marked built when the PR closes every issue it names.
11. Taking the pipeline label off, applying waiting owner commands and the step result check still
    reach every PR that closes the issue, shared ones included. The one exception: the label stays
    on a shared PR whose own issue the pipeline is working on.
12. `docs/system/technical-design.md`, `docs/system/architecture.md` (new module),
    `docs/setup-guide.md`, the glossary row "ticket" and rows MET-35 and MET-39 in
    `docs/product/` (MET-39 narrows MET-27), and `CHANGELOG.md` say the new rule.

## Tests

- AC1, Promise 3, Promise 4: description `Closes #9`, `Closes #7`: the pipeline's next move, the totals, the
  metrics row and the export line all name 7.
- AC2, Promise 4: the example cases in `tests/test_ticket_totals.py`, run against
  `issue_closed_by` and `pulls_closing`.
- AC3: "this does not fix #7" and PR 140's sentence link nothing in the pipeline and the metrics.
- AC4, Promise 2: a PR number, a 404 and a 410 are skipped; a 500 is raised; an issue number gives
  nothing.
- AC5, AC6, Promise 7: `ready` and `/run-next` on 9 stop with the message and start no run, for a
  feature and a bug, with and without an earlier closed PR of 9; a local `spec` run is refused
  before Claude; a closed, merged or fork PR does not stop it.
- Promise 8: `/run-next` and `/approve-spec` on PR 12, with 7 outside the pipeline and 9 in it,
  get the message; a non-approver's `/approve-spec` on PR 12 posts nothing.
- Promise 9: no status comment and no "what you do now" message for 9 appears on PR 12.
- AC8, Promise 10: a PR closing bugs 15 and 20 marks both rows; a row naming 15 and 30 stays and the
  comment names 30.
- AC6: a closed, a merged and a fork PR do not stop the issue.
- AC7, Promise 8: the approver and a stranger comment on the moved PR.
- AC9: the metrics row and the export carry only the counts and cost of the PR's own issue.
- Promise 1: a test that fails when a second closing-word expression appears in `src/`.
- Promise 5: the spec 067 scenarios pass unchanged.
- Promise 6: the metrics source reads the comments of issue 7 and makes no second PR read.
- Promise 11: stopping the work on 9 takes `ai:pipeline` off shared PR 12; an owner command on
  PR 12 is applied when 9 is restarted; the step result check accepts a shared PR.
- Promise 12: no test, a documentation change; the reviewer checks it.

The new stop is added to the every-stop test in `tests/test_next_step.py`.

## Contract

No new setting, label or comment format. On the GitHub client, `issues_closed(pr)` is new, so is
`issues_in(description)` for metrics, which already has the text, and
`closing_lines`, `closers` and `ClosingLines` are removed. `mark_built` takes the set of bugs
instead of one.

## Changes

One PR (size not estimated; if it passes about 400 changed lines, page status goes in a second).

- `adapters/github_files.py`, `adapters/github_rest.py`, `core/github.py`: as in Design.
- `core/ticket_totals.py` loses `ClosingLines`. `core/question_counts.py` loses `issue_named`.
- `adapters/metrics_source.py`: ask the client for the issue of the description.
- `services/issue_prs.py` (new), `services/pipeline_plan.py`, `services/around_step.py`,
  `services/pipeline.py`, `services/status_comment.py`, `services/tell_owner.py`,
  `services/ticket_totals.py`, `services/page_status.py`, `core/page_status.py`.
- The documents of promise 12. The spec PR adds product page rows for AC5 and AC6.
- Existing tests change: those that call `closing_lines`, `closers` or `mark_built`, or import
  `CLOSES` (`test_ticket_totals.py`, `test_ticket_totals_review.py`,
  `test_ticket_totals_units.py`, `test_pipeline_wiring.py`, the page status tests),
  `test_question_counts.py` (its stand-in GitHub has no answer for `/issues/5`), and the stand-in
  clients (`fakes.py`, `totals_fake.py`, `arch_hub.py`, `test_pipeline.py`,
  `test_run_ran_by.py`). On an AI built PR that may need your `/allow-test-change`.

## Spec 068

Its build also changes `services/pipeline.py` and `services/pipeline_plan.py`, with no shared rule.
Whichever is built second rebases and rechecks the 300 line limit of `services/pipeline.py`.

## Non-behavioural criteria

- [ ] Lint, format, types, import layers and tests pass in CI.
- [ ] At least 80% of changed lines covered.
