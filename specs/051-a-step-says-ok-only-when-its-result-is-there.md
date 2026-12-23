# 051: A step says ok only when its result is there

- **Status:** approved (owner, PR #194); built (issue #193)
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #193)
- **Technical plan:** `docs/plans/051-a-step-says-ok-only-when-its-result-is-there.md` (written by
  the engineer after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #193. Extends spec 027 AC4, which already asks for the
  last message when a step ends without its result, and amends spec 029 AC2 (text that is blocked).

## Goal

When a step says "ok", the owner can see its result on GitHub. When there is no result, the owner is
told so at once, with what the team said, and nothing carries on as if it were there.

## Words this spec adds

- **Step result:** what a step must leave on GitHub, as listed in AC1.

## Out of scope

- Judging whether a result is good. The reviews do that.
- The missing labels and the guard that fails to install (issue #169).
- New wording for the messages of steps that worked (issue #170).
- Keeping a run's full transcript in a public repository.
- The steps whose result is already checked: tests, plan challenge, triage of a bug, build and fix.

## Journeys

1. The product owner writes a spec and pushes it, but its PR is not opened. The issue says that the
   PR is missing, on which branch the spec is, and what the team said last. The owner comments
   `/run-next`, and the step goes on from the pushed spec.
2. The lead engineer reviews the code, but its comment is refused. The review does not count, so QA
   does not start, and the owner reads why.
3. QA writes a finding that quotes a line of code. The comment goes through the first time.

## Assumptions

- The team's last message is safe to show on a public repository once secrets are masked and it is
  cut to 2,000 characters. Spec 027 already shows it in the public log.
- A step that asks the owner a question has left its result when the question is on GitHub.

## Acceptance criteria

- **AC1** After Claude finishes a step, the harness looks for the step result that this run left.
  For `spec` and `bug-repro` it is an open PR that closes the issue, or a comment on the issue.
  For `plan` it is a comment on the PR. For `spec-review`, `review-tests`, `bug-check`, `review`
  and `qa` it is the review comment. For `walkthrough` it is the walkthrough of the latest commit.
  (issue #193; #181 and PR 180)
- **AC2** When the step result is missing, the step is not finished: its run record says `error`,
  the command ends with an error, and the pipeline does not start the next step. (issue #193)
- **AC3** A review whose comment names more findings than it added to the findings list is not
  finished either, and the message gives both numbers. (failure case: the list was refused and the
  comment was not)
- **AC4** For a step that is not finished under AC2 or AC3, one comment on the issue or PR says
  what is missing, shows the team's last message, names the branch when work was pushed without a
  PR, and says how to carry on. (issue #193)
- **AC5** The last message in that comment is masked and cut as spec 027 AC5 says; when there was
  none, the comment says so. (safety)
- **AC6** After such a stop, `/run-next` runs the same step again. For `spec` and `bug-repro`, the
  team goes on from the branch named in the comment and does not start a second one. (issue #193)
- **AC7** No message of the harness sends the owner to a comment that was not posted. (issue #193;
  "Read its comment here" on #181)
- **AC8** In a team run, text that a command only passes on goes through whatever it holds:
  backticks, `$(`, semicolons, `&`, `|`, `>` and line breaks. That is text in single quotes, and
  text in a heredoc whose marker is in quotes (`<<'EOF'`). (issue #193)
- **AC9** Command substitution that the shell would run stays blocked: outside quotes, in double
  quotes, and in a heredoc whose marker has no quotes. (safety; spec 001 AC28)
- **AC10** Everything else the guard checks in such text stays as today: secrets, the approvers'
  commands, and code handed to a shell or a program such as Python. (safety; spec 020, spec 029
  AC3)
- **AC11** When the guard blocks a command for its command substitution, the reason says how to
  pass the text: in single quotes, or in a heredoc whose marker is in quotes. (issue #193)
- **AC12** A step that leaves its result works as before, with no extra comment. (non-regression)
- **AC13** A command the guard blocks stays blocked however it is written: after a line that only
  shows the start of a heredoc in quotes or in a comment, inside `eval`, or as a git alias given on
  the command line. (safety; found while planning, not seen in a run)

## Decisions

- It touches two capability pages, build and safety, and stays one spec: the guard's refusal is
  the likely cause and the missing check is why nobody saw it. Fixing one alone leaves the other
  open. AC13 makes it 13 criteria: it is the same reading of quotes as AC8, and doing it apart would
  mean changing that code twice.
- The harness does not open the missing PR itself. It would have to write the cross-spec check,
  which only the team that compared the specs can do.
- Offered and not taken here: running the step again by itself, once, before stopping. It costs
  about $0.50 for a spec and would hide how often this happens.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Run each named step with a stand-in for Claude that leaves its result | Each run record says `ok` |
| AC2 | A review that says it finished and posts nothing | The run record says `error`; the pipeline starts no QA |
| AC3 | A review comment that names 3 findings, with 1 in the list | "The review names 3 findings, but the findings list got 1." |
| AC4 | A spec step that pushes `spec-060-x`, opens no PR and ends with "I could not open the PR" | "The spec step did not finish: no PR closes issue 12. Its work is on the branch `spec-060-x`." followed by "The team's last message: I could not open the PR" and "To carry on, write a comment that starts with `/run-next`, with any answers below it." |
| AC5 | A last message that holds a token; a run with no last message | The token is masked; "The team's last message: none (the run ended with no message from the team)." |
| AC6 | Comment `/run-next` after AC4 | The spec step runs again, and its PR is from `spec-060-x`. That the team follows this is seen in a real run only |
| AC7 | A spec step, a reproduction step and a build step that each post nothing | No message says "Read its comment" |
| AC8 | `gh pr comment 7 --body 'Use the "x" flag; see a & b > c'` with a backtick and `$(` added, over two lines; the same text in `<<'EOF'` | Both are allowed |
| AC9 | The text of AC8 in double quotes, with no quotes, and in `<<EOF` | All three are blocked |
| AC10 | Single-quoted text with a token; with `/approve-spec`; `bash -c` with a merge command in single quotes; `bash <<'EOF'` | All four are blocked, each with today's reason |
| AC11 | The double-quoted command of AC9 | The reason holds "Pass text in single quotes, or in a heredoc whose marker is in quotes (<<'EOF')." |
| AC12 | A full pipeline run in which every step leaves its result | The same comments as before this change |
| AC13 | A merge command on the line after `echo "<<X"`; after `# <<X`; in `eval '...'`; as `git -c alias.x='!...' x` | All four are blocked: "Only the owner approves or merges; no role may do it." |
