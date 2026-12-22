# Plan 044: Count the interview's tokens only on the issues it created, technical design

Technical plan for `specs/044-interview-counts-only-its-own-issues.md`.

Today the harness lists the issues the App opened since the interview started, so another run's
issue is taken for its own. Instead, the interview creates its issues through a harness command
that writes down each request and its answer. The harness reads that account afterwards.

## Contract

**The command.** `harness-issue create --title T [--label L]... [--milestone N]`, the body on
standard input (a quoted heredoc). It works only when `VIDHI_ISSUE_ACCOUNT` is set, which only the
terminal interview does. It prints the new number and link, or says the issue was not created, or
says it may have been created and to check the issue list before trying again.

**The account.** A temporary file of JSON lines, one per event:

| Line | Written by | When |
|---|---|---|
| `{"event": "open"}` | the harness | before Claude Code starts |
| `{"event": "asked", "ask": id}` | the command | before the request to GitHub |
| `{"event": "created", "ask": id, "number": n}` | the command | GitHub gave a number |
| `{"event": "refused", "ask": id}` | the command | GitHub answered 400 to 499 |

**Reading it.** Known own issues are the numbers on `created` lines. Unsure, reason (a): an `asked`
with no `created` or `refused`. Reason (b): no file, no `open` first line, a line that cannot be
read, or an answer to a request that was never noted. Numbers on good lines still count.

**Clear refusal** (the spec leaves the term open): a 400 to 499 answer, rate limits included. A
500 to 599 answer, a dropped connection, a timeout or an unreadable success answer is not one.
A problem found before the request (no token, bad project settings) writes no line.

**When the account cannot be written.** The command still creates the issue and removes the file,
so it reads as missing. The interview is never stopped by the counting.

**Terminal lines.** `<reasons>` is one or both of "a request to create an issue got no clear
answer" and "the account of what the interview did is missing or cannot be read".

| Case | Line |
|---|---|
| Created none | No issue was created, so no run record was posted. (as today) |
| Unsure, none known | The interview could not tell which issues it created: `<reasons>`. No run record was posted and tokens and cost are unknown. Look for new issues on `<issue list link>`. |
| Unsure, some known | An issue the interview created may be without a run record: `<reasons>`. Look for new issues on `<link>`. |
| A post failed | No run record on issue N: `<error>`. The interview will not post it again. |
| Any record posted | Run records posted on issues N, M. Issue N holds the tokens and cost. (or "holds the tokens and cost: unknown", or "No issue holds the tokens and cost.") |

In the "none known" case a token problem joins that one line, and the usual "tokens and cost are
unknown" line is not printed.

## Changes

- `core/issue_account.py` (new): the line formats and `read_account(text | None) -> IssueAccount`
  (`known: tuple[int, ...]`, sorted and unique; `unsure: tuple[str, ...]`).
- `adapters/issue_account.py` (new): `open_account()` (temporary folder, the `open` line, `env`,
  `read()`) and the append used by the command.
- `services/create_issue.py` (new): note, ask GitHub, note the answer.
- `cli/issue.py` (new) and `pyproject.toml`: the `harness-issue` script. No new dependency.
- `adapters/github_issues.py`: `create_issue` takes an optional milestone.
  `issues_opened_since` goes, since nothing else uses it.
- `services/interactive_step.py`: opens the account for the issue step, adds its settings to
  Claude Code's, reads it after the run and passes it in `InterviewRun.account`. The token warning
  moves to `interview_record`.
- `services/interview_record.py`: records go on `account.known`. The lowest is the only holder:
  if its post fails, the others still name it and no other issue takes the numbers. If the owner's
  sign-in cannot be read, `ran_by` is `unknown` and the records are still posted.
- `core/guard.py`, `cli/hook.py`, `config/env.py`: in a terminal interview, refuse other ways of
  creating an issue (`gh issue create`, a `gh api` write to `.../issues`, the GraphQL
  `createIssue`, an MCP create-issue tool), in either shell tool, and any command that names
  `VIDHI_ISSUE_ACCOUNT`. Without this a skipped command would read as "created none". Comments on
  an issue and searches stay allowed.
- `skills/issue/SKILL.md`: step 10 uses the command. Comment mode on GitHub keeps `gh api`.
- `docs/system/architecture.md` and `technical-design.md`: the new modules and how own issues are
  known.

## Tests

The stand-in Claude Code runs the real command code against a fake GitHub, so the account is
written the way a real run writes it.

- AC1: the fake GitHub holds another bot issue opened during the interview, below and above the
  own ones; it gets no comment. The guard refuses each other way of creating an issue.
- AC2: own issues with other numbers between them all get a record; the account settings are in
  the environment Claude Code is given.
- AC3: with three own issues the lowest holds the numbers and the others name it; a lower number
  that is not own never does.
- AC4: a request with no answer (connection dropped, 500), and a deleted, emptied or garbled
  account, each with no number: nothing is posted.
- AC5: each of those prints one line with its reason, both reasons when both hold, and the link.
- AC6: the weekly file for a PR closing an issue that interview left alone has no tokens, cost or
  unknown run.
- AC7: an unsure interview keeps its exit code; an account that cannot be written still creates
  the issue.
- AC8: unsure with none known and no token report gives one line with both reasons, and no second
  "unknown" line.
- AC9: one created and one unanswered request: one record, holding the numbers.
- AC10: that case prints the one "may be without" line with its reason and the link.
- AC11: the closing line names the recorded issues and the holder, and says "unknown" when the
  numbers are unknown.
- AC12: the holder's post fails: it is named as without a record, the others point to it, the line
  says no issue holds the numbers, and the weekly file gets none. A failed non-holder is left out
  of the list.

## Existing tests that need the owner's decision

The tests step will post a test dispute for these before changing any:

- `tests/test_run_ran_by.py` (spec 034 AC5 to AC8) and `tests/test_interview_usage.py` (spec 042)
  tell the harness about issues only through the GitHub listing. Their shared setup must create
  the issues through the command instead. The assertions stay.
- `test_the_next_issue_holds_them_when_the_lowest_refuses_the_record` (spec 042 AC7) asserts what
  AC12 replaces. It needs to be removed.

## Risks

- The guard reads command text, so an issue created by a script the agent wrote would not be in
  the account and would get no record and no warning. It never lands on the wrong issue.
- The account is a file in the temporary folder, which the run can write. The guard refuses
  commands that name it; this is not a sandbox.
- The model may put text in a title or body that the guard already refuses (backticks, secret file
  names). This is true of today's `gh api` call too; the model rewords and runs it again, and no
  line is noted for a refused command.
- The change may pass 400 lines, mostly tests. It is one behaviour, so no split is proposed.

## Rejected options

- Filter the listing by time, author or title: any such guess can still pick another run's issue.
- A hook after each tool call that reads `gh api` output: the output varies with the flags used,
  and working out which command creates an issue is fragile.
- Reading Claude Code's session files: their format is not ours, and clearing the conversation
  starts another file.
- Telemetry logs: they report that a tool ran, and do not reliably carry the number returned.
- A hidden marker the model writes in each issue: a forgotten marker looks like "created none".
- The model listing its issues at the end: lost if the session ends early.

## Checks

- C1 (AC2, AC9): in a real interview the command finds the account after `/clear` and a model
  change, and the guard refuses `gh issue create`. By hand, not in CI.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.
