# 059: The GitHub interview updates the same issue

- **Status:** approved (owner); built (issue #215)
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
  and body become those of the latest draft shown, word for word, also when the text holds a command
  word or a hidden line of the harness. No new issue is opened for a line with one requirement.
  (owner, 2026-12-23; spec 005 AC7)
- **AC2** The title and body as they were are posted in a comment on the issue before they are
  replaced. A text too long for one comment is posted in several, with nothing left out. Command
  words and hidden lines inside the copied text count for nothing. (owner, 2026-12-23)
- **AC3** After the update the issue is open, the `interview` label is off, and it has the draft's
  labels. Of `feature` and `bug` it has only the draft's one; other labels it had stay. It gets the
  milestone the draft names, and keeps its own when the draft names none. (owner, 2026-12-23)
- **AC4** A last comment says the issue was updated and that adding the `ready` label starts the
  work. The questions and answers stay on the issue. When the spec is written, the issue's new body
  is the requirement, and it holds where an earlier comment differs. (owner, 2026-12-23)
- **AC5** When the line was split into several requirements, one comment shows every draft, in
  order, and one create command does them all: the first updates this issue and each other one
  opens a new issue under the project's agent App. The last comment links every new one. (spec 019
  AC1 to AC5)
- **AC6** When part of the work fails, or the run stops or runs out of time before it is done, a
  comment says what was not done and to comment the create command again, and the `interview` label
  stays on. (failure message rule)
- **AC7** A create command after such a failure uses the same draft, without asking for a new one,
  and does only what is missing: no second new issue, every new issue linked, no second copy of the
  first title and body, and the copy kept is the first one. Until it is done, other comments change
  nothing. (edge case of AC6)
- **AC8** An issue is never both in its interview and being built. The `ready` label put on an
  issue that has the `interview` label is taken off, and a comment says to finish the interview, or
  take the `interview` label off, and then add `ready`. The same happens when `interview` is put on
  an issue that has `ready`. The `interview` label on an issue whose work has started is taken off,
  and a comment says why. (owner, 2026-12-23)
- **AC9** The `interview` label on an issue that someone other than an approver opened starts no
  interview, and a comment says to open a new issue with the line. After the update, later comments
  start no interview run. (spec 001 AC13; spec 026 AC7)
- **AC10** The weekly metrics count every interview run on the issue for the merged change that
  closes it, in the same columns as an interview in the owner's terminal, without the interview's
  run time. A split line is counted once, on this issue. When a run left no record, the figures are
  shown as unknown, never as 0. (owner, 2026-12-23; spec 042 AC1 to AC11)
- **AC11** The number of questions asked is recorded once, on this issue, however often the create
  command is repeated. (spec 039 AC1, AC6)
- **AC12** The setup guide and the issue step's own help say that the interview updates the issue.
  (owner usability)

## Decisions

- Spec 026 AC5, AC6, AC8 to AC10 stand as they are. AC3 and AC7 stand, and AC9 here narrows AC3:
  the issue itself must be an approver's.
- Spec 039 AC6 changes: the question count goes on this issue, not on the first issue created.
- Spec 015 AC14 (planned) already has the interview update an existing issue; both behave alike.
- AC10 is new behaviour: today the weekly metrics count an interview on an issue only when it ran
  in the owner's terminal.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Label an issue `interview`, give a line that holds the text of the create command, answer until the draft, comment `/create` | The same issue number has the draft's title and body; no issue was opened |
| AC2 | As AC1, with a first body near the longest GitHub allows | Comments starting `The title and body before the interview:` that hold all of it, posted before the edit |
| AC3 | As AC1, on an issue with `backlog` and `bug`, with a draft labelled `feature` and naming a milestone; again with none named | `interview` and `bug` gone; `feature` and `backlog` there; the named milestone, then the issue's own |
| AC4 | As AC1, then read the comments and the issue step for the spec | The comment `This issue now holds the full requirement. Add the ready label to start the work.`; the step's help says the body holds |
| AC5 | Start from a line that asks for two separate things, and accept both | One comment with both drafts; this issue holds the first; one new issue; the last comment links it |
| AC6 | In a test, let GitHub refuse the label change; then stop a run part way | The comment `Not finished: <what was not done>. Comment /create to try again.`; `interview` still on |
| AC7 | With a split line, fail after the new issue is opened, comment a change, then `/create` | The change comment changes nothing; one new issue, linked; one copy of the first text |
| AC8 | Add `ready` while `interview` is on; add `interview` to a ready issue; add it to an issue already running | The added or old label is taken off and one comment says why; no step starts, or the running work goes on |
| AC9 | An approver labels another person's issue `interview`; comment after an update | The comment `The interview runs only on an issue an approver opened. Open a new issue with your line.`; no run |
| AC10 | Merge a change that closes an issue interviewed on GitHub, run the weekly metrics; repeat with a run that was cut off | The change's row includes the runs' tokens and cost and no run time; then `runs_usage_unknown` counts the cut off run |
| AC11 | Comment `/create` twice after AC6 | One hidden questions line, on this issue |
| AC12 | Read the setup guide and the issue step's help | Both say the interview issue is updated and stays open |
