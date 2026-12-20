# 026: The issue interview runs on GitHub, by comments

- **Status:** draft (awaiting the owner's approval of the ACs)
- **Owner:** Claude-generated
- **Phase:** v0.2.0 (milestone 1 on GitHub, re-scoped by the owner on 2026-12-18 to what the
  first Vaikhari feature needs; the owner kept the interview in v0.2.0 on 2026-12-18)
- **Technical plan:** `docs/plans/026-issue-interview-on-github.md` (drafted with this spec at the
  owner's request of 2026-12-18; checked again after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #94; the owner's choice of 2026-12-18 that the interview should be possible
  both in the terminal (spec 025) and on GitHub.

## Goal

The owner can shape a rough line into an issue through the requirement interview of spec 005
without a terminal, for example from a phone. The owner opens an issue on GitHub with the rough
line, labels it for the interview, and answers the product owner's questions in comments. The new
issue is created only when the owner comments the create command.

## Who it is for

- **The owner**, who starts each requirement as a rough line and is not always at the computer.

## Out of scope

- What the interview asks and how (spec 005 and spec 019). This spec only lets it run on GitHub.
- The interview in the owner's terminal. That is spec 025.
- Running the interview while the pipeline is off. The pipeline switch keeps every team run on
  GitHub off, and this one too.

## Journeys

1. **From a line to an issue.** The owner opens an issue whose title or body is the rough line and
   puts the interview label on it. The product owner comments with possible duplicates, what it
   already knows and its first question. The owner answers in a comment; the product owner
   comments its next question, and so on. At the end it comments the decisions and the draft. The
   owner comments the create command, and the new issue is created and linked; the interview issue
   is closed.
2. **The short form.** The owner starts the rough line with the short marker. The product owner
   asks a few questions per comment, as spec 005 AC8 allows.
3. **Stopping.** The owner closes the interview issue, or takes the label off, before the create
   command. No issue is created and no more questions come.
4. **Too early.** The owner comments the create command before the draft was shown. The product
   owner answers that the draft comes first, and nothing is created.
5. **Someone else comments.** A person who is not an approver comments on the interview issue.
   Nothing runs.

## Assumptions

- The interview on GitHub uses the same switch, the same approvers and the same agent App as the
  pipeline, so a project that already runs the pipeline needs no new setup for it.
- The interview ends in a new issue, and the interview issue is closed with a link to it. The
  questions and answers stay readable on the interview issue as the record of how the requirement
  was shaped.

## Acceptance criteria

- **AC1** When an approver puts the interview label on an issue, the product owner reads the
  issue's title and body as the rough line and comments on that issue: possible duplicates, what it
  already knows, how many decisions are open, and its first question. (owner, 2026-12-18; spec 005
  AC1, AC2)
- **AC2** Each later comment by an approver on that issue starts one product-owner run. The run
  reads the whole issue and comments either the next single question or, when no decision is left
  or the approver said that is enough, the decisions and the full draft. Then it stops until the
  next approver comment. (owner, 2026-12-18; spec 005 AC2, AC3, AC5, AC7)
- **AC3** Comments by anyone who is not an approver, including the team's own comments, and the
  interview label put on by anyone who is not an approver, start nothing. (owner, 2026-12-18; the
  approver rule of the pipeline's gate comments)
- **AC4** Only after an approver comments the create command on the interview issue is the issue
  created, in the form's layout, under the project's agent App. The interview issue then gets a
  comment with the new issue's link and is closed. (spec 005 AC7; spec 001 AC13)
- **AC5** A create command before the draft was shown is answered with a comment saying the draft
  comes first, and creates nothing. (failure message rule; spec 005 AC7)
- **AC6** When the rough line on the interview issue starts with the short marker, the product
  owner runs the short Q&A, a few questions per comment. (spec 005 AC8)
- **AC7** When the interview issue is closed, or its interview label is taken off, before the
  create command, no issue is created and no further question is posted. (spec 005 AC7)
- **AC8** When approver comments arrive while a run on the same interview issue is still going,
  the runs take turns, one at a time, and the next run reads every comment that arrived meanwhile.
  (edge case of AC2)
- **AC9** While the pipeline is off, the interview label and comments start nothing, as with every
  other pipeline event. (non-regression, the pipeline switch)
- **AC10** Each run on GitHub is a team step like any other: the product owner's rules, the guard,
  the turn cap, and a run record on the interview issue. (spec 001 AC29, AC30; spec 002 AC43)
- **AC11** The interview label, the create command and the short marker are named in the setup
  guide and in the issue step's own help. (owner usability)

## Decisions

- Builds on spec 005 and spec 019; it replaces none of their criteria.
- Both ways are in scope: the owner chose this on 2026-12-18. Spec 025 is the terminal; this spec
  is GitHub. They are two specs because together they would need 20 criteria, over the limit of 12
  in spec 019 AC6, and each can ship alone.
- The interview stays in v0.2.0: the owner chose this on 2026-12-18.
- The interview on GitHub costs one Claude run per approver comment, each reading the whole issue.
  The owner accepted this by choosing both ways; the terminal stays the cheaper way at a computer.
- The interview ends in a new issue rather than rewriting the interview issue, so the questions and
  answers stay as the record (see Assumptions).
