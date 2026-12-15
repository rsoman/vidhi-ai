# 006: Rule on disputed findings by comment

- **Status:** draft (awaiting the owner's approval of the ACs)
- **Owner:** Claude-generated
- **Phase:** v0.2.0 (milestone 1 on GitHub: everything before Vaikhari adopts the harness)
- **Technical plan:** `docs/plans/006-rule-on-disputes-by-comment.md` (written after the ACs are
  approved)
- **Source:** issue #18, spec 002 AC18, AC24, AC28 and AC42.

## Goal

The owner settles a disputed finding where they already review, with a `/uphold <id>` or
`/dismiss <id>` comment on the pull request, instead of running a harness command on their own
computer. The ruling counts only from an approver, changes the findings record the same way the
command on the computer does today, and is answered on the PR so the owner sees it took effect.

## Who it is for

- **The owner**, and any other approver the project names, who rules on findings the engineer
  rejected.
- **The engineer**, who waits on the ruling before fixing or closing the finding.

## Out of scope

- Test disputes, where the engineer thinks a frozen test is wrong. They already have their own
  comment (`/allow-test-change`), checked by the test guard (spec 002 AC12).
- Starting the next fix round from the comment by itself. That comes with the pipeline running from
  GitHub (issue #20). Until then the ruling takes effect when the next step runs (AC6).
- Making a finding blocking: already built as `block <id>` (spec 002 AC42).

## Journeys

1. **Rule.** The engineer rejects finding R3 with evidence, and the PR shows as disputed. The owner
   reads both sides on the PR and comments `/uphold R3` (the finding stands and must be fixed) or
   `/dismiss R3` (the finding is closed), optionally with a reason after the id.
2. **See it applied.** The next time a step runs on the PR, or when the owner asks the harness to
   apply waiting commands, the ruling is recorded and the harness replies on the PR saying what it
   changed. When no dispute is left, the PR no longer shows as disputed.
3. **A ruling that cannot apply.** A ruling from someone who is not an approver, on an unknown id,
   or on a finding that is not disputed changes nothing and gets a reply saying why.

## Assumptions

- The ruling uses the same trust rule as the gate comments and `block <id>`: only an approver
  writing as themselves counts, never the team's identity and never Claude in the approver's own
  session (spec 001 AC13, spec 002 AC24).

## Acceptance criteria

Sources: issue #18, spec 002 AC18, AC24, AC28 and AC42. Questions for the owner are marked
**Owner decision** with the recommended answer written into the AC.

- **AC1** An approver's comment `/uphold <id>` on a disputed finding records it as upheld: the
  finding stands, and the engineer fixes it in the next fix round. (issue #18, spec 002 AC18)
- **AC2** An approver's comment `/dismiss <id>` on a disputed finding records it as dismissed: the
  finding is closed and never blocks again. (issue #18, spec 002 AC18)
- **AC3** Text after the id is kept as the owner's reason and shown with the ruling in the findings
  record. A ruling with no reason is valid. (edge case)
- **AC4** **Owner decision.** One comment can rule on several findings, such as `/uphold R3 R5`.
  Each id is ruled on separately: a valid one is applied even when another in the same comment is
  refused. (edge case, recommended to save the owner comments)
- **AC5** The same command from anyone who is not an approver, from the team's identity, or written
  by Claude in an approver's session changes nothing and gets a reply saying only an approver can
  rule. (spec 002 AC24, spec 001 AC13)
- **AC6** A ruling takes effect the next time any step runs on the PR, before that step's gates are
  checked, and whenever the owner asks the harness to apply the PR's waiting commands. It is the
  same moment `block <id>` takes effect today. (issue #18 scope, spec 002 AC42)
- **AC7** Every ruling gets one reply on the PR saying what changed (finding, old status, new
  status), or why nothing changed. (issue #18)
- **AC8** A ruling on a finding that is not disputed changes nothing; the reply gives the finding's
  current status and says only disputed findings can be ruled on. (issue #18)
- **AC9** A ruling on an id the PR does not have changes nothing; the reply lists the open disputed
  ids. (spec 002 AC28)
- **AC10** Each ruling is applied once. A comment already answered is never applied again, and
  editing it afterwards changes nothing. (edge case)
- **AC11** When two rulings on the same finding wait at once, the earlier comment wins and the later
  one gets the reply from AC8, naming the ruling that already applied. (edge case: two approvers, or
  the owner changing their mind before a step ran)
- **AC12** When the last disputed finding on a PR is ruled on, the PR stops showing as disputed.
  While any dispute is open, the PR cannot be marked ready. (spec 002 AC18)
- **AC13** When the findings record cannot be read or saved, no ruling is applied, no reply is
  posted, and the step that was about to run stops with a message saying so, so the rulings apply
  on the next try. (edge case, same as `block <id>` today)
- **AC14** The owner's rulings stay visible to the metrics and the export as upheld and dismissed,
  as rulings made on the computer are today. (spec 002 AC32, AC45)

## Decisions

- Issue #18 asked whether this lands with the pipeline on GitHub (issue #20) or before it. This spec
  puts it before: the ruling is read when the next step runs (AC6), so it works with today's manual
  runs and needs nothing from issue #20. Issue #20 can later start a fix round straight from the
  comment.
- The command on the computer (`harness-ledger move`) stays for approvers who prefer it.
- **Owner decision needed on AC4.** Recommended yes: several ids in one comment, each applied or
  refused on its own. The alternative is one id per comment, which is simpler to read in the PR
  history but costs a comment per finding.
