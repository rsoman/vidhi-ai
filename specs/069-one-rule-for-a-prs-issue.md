# 069: One rule decides which issue a pull request belongs to

- **Status:** approved (owner); built (issue #294)
- **Owner:** Claude-generated
- **Phase:** issue #294
- **Technical plan:** `docs/plans/069-one-rule-for-a-prs-issue.md` (written by the engineer after the
  ACs are approved)
- **Plan review:** needed
- **Source:** issue #294 and the owner's answers of 29 Dec 2026. Uses spec 067 AC4 (the lowest
  number) as the rule everywhere.

## Goal

The owner sees the same pull request worked on, counted and reported under the same issue.

## Words this spec adds

- **Closing line:** a line of a PR description that starts with a closing word (close, fix or
  resolve, in any of GitHub's forms) and an issue number, alone or after a `-` or `*` list mark.
- **Shared PR:** for an issue, an open PR with a closing line for it that belongs to a
  lower-numbered issue.

## Out of scope

- Closing lines that name another repository or give a web address.
- Issues linked to a PR by hand in GitHub's sidebar.
- Changing what GitHub itself closes when a PR is merged.
- Warning about a closing word in the middle of a sentence.

## Journeys

1. A PR description has a closing line for issue 9 and one for issue 7. The team, the ticket totals
   and the weekly metrics all treat it as the PR of issue 7.
2. The owner labels issue 9 `ready` while that PR is open. The harness says that the PR is worked on
   under issue 7 and what to change, and starts nothing.

## Assumptions

- GitHub closes an issue for a closing word anywhere in a description. The harness links only a
  closing line, so the two can differ (owner's answer 2).
- Only the first issue on a line counts, as the totals read it today: `Closes #9, closes #7` names
  9 only. A quoted, numbered, checkbox or bold line is not a closing line.
- A PR belongs to the lowest number even when that issue is already closed, as the totals do today.

## Acceptance criteria

- **AC1** A PR with closing lines for several issues belongs to the lowest-numbered one, and the
  team's work on the PR, the ticket totals, the weekly metrics file and the export all use that
  issue. (issue #294, "Done when" 1; spec 067 AC4; owner's answer 4)
- **AC2** A closing line shown only as an example, in code or in a hidden comment, links the PR to
  no issue anywhere. (issue #294, "Done when" 2; negative case)
- **AC3** A closing word that does not start a line links the PR to no issue anywhere, so "this
  does not fix #7" links nothing. (issue #294; owner's answer 2; negative case)
- **AC4** A number in a closing line that is a PR, or that GitHub does not have, is skipped, and the
  PR belongs to the lowest of the others, or to no issue. (spec 067 AC4; edge case)
- **AC5** When the owner labels an issue `ready`, comments `/run-next`, or runs the spec, bug or bug
  reproduction step for it, the issue has no open PR of its own and there is a shared PR, the owner
  is told which PR and which issue it belongs to, and no run of the team starts, on GitHub or on the
  owner's computer. (owner's answer 3; negative case)
- **AC6** A PR that is closed, merged or from a fork never stops an issue in this way. (edge case)
- **AC7** An approver's `/run-next` or gate comment on a PR whose own issue the pipeline does not
  run, while another issue it closes is run by the pipeline and has no open PR of its own, gets the
  message of AC5; the same comment from anyone else gets the reply it gets today. (owner's answer 3;
  spec 011 AC4)
- **AC8** When a PR with closing lines for several bugs is delivered, a product page row marked not
  yet working is marked built when the PR has a closing line for every bug the row names; otherwise
  it stays and the PR gets a comment naming the other bugs. (spec 041 AC10; repeat case)
- **AC9** The weekly metrics file and the export show an issue's question counts and interview cost
  only on a PR that belongs to that issue; those of another issue the PR has a closing line for are
  not shown. (owner's answer 4; changes spec 039 AC7, AC8 and spec 042 AC8 for such a PR)

## Decisions

- Owner, 29 Dec 2026: (1) a spec before the code; (2) a closing word in the middle of a sentence
  never links; (3) work on an issue with a shared PR stops and says why; (4) the weekly metrics use
  the same rule.
- The number follows spec 068, issue #287.
- The spec stays whole: it has one goal, one rule for which issue a PR belongs to, and the three
  product pages only show its effects.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | An open PR 12 with a closing line for 9 above one for 7, issue 7 run by the pipeline; an approver comments `/run-next` on it; then it is merged, with a run record on it and an interview on issue 7 | The comment acts on issue 7; the totals line of issue 7 counts the run; the metrics row and the export line carry issue 7's figures |
| AC2 | A PR whose only closing lines are in a code block and in a hidden comment | The PR is a ticket on its own, and the pipeline does not treat it as any issue's PR |
| AC3 | A description "This does not fix #7." and one "Built as planned. Closes #7" | Neither PR is linked to issue 7 in the pipeline, the totals or the metrics |
| AC4 | Closing lines for a PR number, for a deleted issue and for issue 9 | The PR belongs to issue 9 |
| AC5 | PR 12 is open with closing lines for 7 and 9; the owner labels 9 `ready` or comments `/run-next` on it; then runs the spec step for 9 on their computer | Under the heading `What you do now`, two numbered actions: `Change the description of PR #12 so that it closes only one of them.` and then, on GitHub, ``Comment `/run-next` to carry on.``, or on the computer ``Run `/vidhi:run 9` in Claude Code to carry on.``; below them `Why: PR #12 is worked on under #7, the lowest issue it closes, so nothing is started for #9.` No run of the team |
| AC6 | The same with PR 12 closed, then merged, then from a fork | Issue 9 starts as it does today |
| AC7 | Issue 9 is run by the pipeline and has no PR of its own, issue 7 is not; an approver, then another account, comments `/approve-spec` on PR 12 | The approver gets the message of AC5; the other account gets no reply |
| AC8 | A PR with closing lines for bugs 15 and 20; one row names 15, one names 20, one names 15 and 30 | The first two rows are marked built; the third stays and a comment on the PR names bug 30 |
| AC9 | A merged PR with closing lines for 7 and 9, question counts and an interview on each issue; run the weekly metrics and the export | The row and the export lines carry issue 7's counts and cost, none of issue 9's |
