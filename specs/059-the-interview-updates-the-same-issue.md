# 059: The GitHub interview updates the same issue

- **Status:** draft
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #215)
- **Technical plan:** `docs/plans/059-the-interview-updates-the-same-issue.md` (written by the
  engineer after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #215, asked by the owner on 2026-12-23. Replaces spec 026 AC4, the end of
  spec 026 journey 1, and spec 026's decision that the interview ends in a new issue.

## Goal

A requirement keeps one issue from the owner's first line to the merged change, so its questions,
answers and cost are all in one place.

## Out of scope

- The interview in the owner's terminal. It starts from a line, not from an issue.
- What the interview asks and how it shows the draft.
- Starting the pipeline by itself. The owner still adds the `ready` label.

## Journeys

1. **From a line to a full issue.** The owner opens an issue with the rough line, adds the
   `interview` label, answers the questions and comments the create command under the draft. The
   same issue now has the draft's title and body. A comment keeps the first title and body and says
   to add the `ready` label.
2. **A line with several requirements.** The first one stays on this issue. Each other one gets its
   own new issue, linked from a comment here.
3. **Something fails.** A comment says what was not done. The owner comments the create command
   again, and only the missing part is done.

## Assumptions

- The first title and body are worth keeping where a reader sees them, not only in GitHub's edit
  history.
- A change to the draft is asked for in a comment before the create command; the product owner then
  shows a new draft.

## Acceptance criteria

- **AC1** When an approver comments the create command after the draft, the interview issue's title
  and body become those of the latest draft shown, word for word. No new issue is opened for a line
  with one requirement. (owner, 2026-12-23; spec 005 AC7)
- **AC2** The title and body as they were are posted in a comment on the issue before they are
  replaced. A text too long for one comment is posted in several, with nothing left out. (owner,
  2026-12-23)
- **AC3** After the update the issue is open, the `interview` label is off, and it has the draft's
  labels, `feature` or `bug` among them. Labels it already had stay. It gets the milestone the
  draft names, and keeps its own when the draft names none. (owner, 2026-12-23)
- **AC4** A last comment says the issue was updated and that adding the `ready` label starts the
  work. The questions and answers stay on the issue. (owner, 2026-12-23)
- **AC5** When the line was split into several requirements, the first one updates this issue and
  each other one opens a new issue. The last comment links every new one. (spec 019 AC1 to AC5)
- **AC6** When part of the work fails, a comment says what was not done and to comment the create
  command again, and the `interview` label stays on. (failure message rule)
- **AC7** A create command after such a failure does only what is missing: no second new issue, no
  second copy of the first title and body, and the copy kept is the first one. (edge case of AC6)
- **AC8** While an issue has the `interview` label, the `ready` label starts no work on it, and a
  comment says to finish the interview, or to take the `interview` label off, and then to add
  `ready` again. (owner, 2026-12-23: the issue must not be built from a half finished interview)
- **AC9** After the update, later comments on the issue start no interview run. (spec 026 AC7)
- **AC10** The weekly metrics add the tokens and estimated cost of every interview run on the issue
  to the merged change that closes it, without the interview's run time. A figure that is not known
  is shown as unknown, never as 0. (owner, 2026-12-23; spec 042 AC1 to AC11)
- **AC11** The setup guide and the issue step's own help say that the interview updates the issue.
  (owner usability)

## Decisions

- Spec 026 AC3, AC5, AC6 and AC8 to AC10 stand as they are.
- AC10 is new behaviour: today the weekly metrics count an interview on an issue only when it ran
  in the owner's terminal.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Label an issue `interview`, answer until the draft, comment `/create` | The same issue number has the draft's title and body; no issue was opened |
| AC2 | As AC1 | A comment `The title and body before the interview:` followed by both, posted before the edit |
| AC3 | As AC1, on an issue that also has the label `backlog` | Open; `interview` gone; `feature` or `bug` added; `backlog` still there |
| AC4 | As AC1 | The comment `This issue now holds the full requirement. Add the ready label to start the work.` |
| AC5 | Start from a line that asks for two separate things, and accept both | This issue holds the first; one new issue; the last comment links it |
| AC6 | Let GitHub refuse the label change | The comment `Not finished: <what was not done>. Comment /create to try again.`; `interview` still on |
| AC7 | After AC6, allow the change and comment `/create` | The label comes off; one copy of the first text; no extra issue |
| AC8 | Add `ready` while the `interview` label is on | No step starts; the comment `This issue is still in its interview. Finish it, or take the interview label off, then add ready again.` |
| AC9 | Comment on the issue after the update | No run starts |
| AC10 | Merge a change that closes an issue interviewed on GitHub, then run the weekly metrics | The change's row includes the interview runs' tokens and cost |
| AC11 | Read the setup guide and the issue step's help | Both say the issue is updated, and neither says a new one is opened |
