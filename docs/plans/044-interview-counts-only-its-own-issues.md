# Plan 044: Count the interview's tokens only on the issues it created, technical design

Technical plan for `specs/044-interview-counts-only-its-own-issues.md`.

Today the harness lists the issues the App opened since the interview started, so another run's
issue is taken for its own. Instead, the interview creates its issues through a harness command
that writes down each request and its answer. The harness reads that account afterwards.

## Contract

**The command.** `harness-issue create --title T [--label L]... [--milestone N]`, the body on
standard input (a quoted heredoc). It works only when `VIDHI_ISSUE_ACCOUNT` is set, which only the
terminal interview does. It ends in one of three ways:

- created: it prints the new number and link;
- refused before anything is sent: it says why, and that the issue was not created;
- sent, but no number back: it says what failed (with GitHub's status code, if any) and to check the
  issue list before trying again.

**The account.** A temporary file of JSON lines, one per event:

| Line | Written by | When |
|---|---|---|
| `{"event": "open"}` | the harness | before Claude Code starts |
| `{"event": "asked", "ask": id}` | the command | before the request to GitHub |
| `{"event": "created", "ask": id, "number": n}` | the command | GitHub gave a number |

**Reading it.** Known own issues are the numbers on `created` lines. Unsure, reason (a): an `asked`
with no `created`. Reason (b): no file, no `open` first line, a line that cannot be read, or a
`created` for a request that was never noted. Numbers on good lines still count.

**Clear refusal** (the spec leaves the term open; owner, 2026-12-22): the issue is refused with a
logical reason. A 4XX or 5XX answer is a failure, not a refusal. GitHub sends every rejection as
one of those, so no answer from GitHub counts as a refusal. A clear refusal is therefore one made
before the request is sent: an empty title, no token, bad project settings, or a command the guard
blocks. It writes no line, so it reads as "created none". Once `asked` is written, anything but a
number leaves the interview unsure: a 4XX or 5XX, a dropped connection, a timeout or an unreadable
success answer.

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
- AC4: a request with no number back (connection dropped, 422, 500), and a deleted, emptied or
  garbled account, each with no number: nothing is posted. A request the command refuses before
  sending leaves no line and reads as "No issue was created".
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

## Existing tests that change

The owner approved this on PR 168 (2026-12-22): impacted tests follow this spec's criteria. The
tests step changes them in the `Red:` commit, before the test review freezes the tests.

- `tests/test_run_ran_by.py` (spec 034 AC5 to AC8): the stand-in session creates its issues through
  the command, and the fake GitHub no longer lists issues. The assertions stay. The "no issue" test
  keeps someone else's issue on GitHub while the session creates none.
- `tests/test_interview_usage.py` (spec 042): the same change to `_interview`. The assertions stay,
  except in the next test.
- `test_the_next_issue_holds_them_when_the_lowest_refuses_the_record` (spec 042 AC7, replaced): it
  is rewritten for this spec's AC12. Issue 42 gets a record that names 41 and holds nothing.
- `test_with_several_issues_the_lowest_holds_the_numbers` is still true and also gets this spec's
  AC3 tag.

## Risks

- The guard reads command text, so an issue created by a script the agent wrote would not be in
  the account and would get no record and no warning. It never lands on the wrong issue.
- Because a 4XX is not a refusal, a request GitHub rejects (an unknown label, say) leaves the
  interview unsure. If the retry then works, the terminal still says an issue may be without a run
  record, although none is.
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
- Treating a 400 to 499 answer as a refusal (the first version of this plan): the owner ruled that
  it is a failure.
- A hidden marker the model writes in each issue: a forgotten marker looks like "created none".
- The model listing its issues at the end: lost if the session ends early.

## Checks

- C1 (AC2, AC9): in a real interview the command finds the account after `/clear` and a model
  change, and the guard refuses `gh issue create`. By hand, not in CI.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.
