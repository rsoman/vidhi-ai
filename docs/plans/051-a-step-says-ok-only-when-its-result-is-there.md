# Plan 051: A step says ok only when its result is there, technical design

Technical plan for `specs/051-a-step-says-ok-only-when-its-result-is-there.md`.

## How this can fail

**How it can fail**

- The guard reads quotes differently from the shell, and a command the shell would run is taken for
  text. This is the worst case. So the guard relaxes only for a short list of programs that pass text
  on, and only when it can follow every quote. In any other case the rules of today apply.
- A good step is reported as unfinished because its comment does not look as expected. Then the
  pipeline stops for nothing. The result checks use the hidden lines the skills already ask for, and
  the harness's own comments never count as a result.
- A review adds its findings, but its comment fails. The next try would add them a second time. So the
  findings of an unfinished review are taken back, as for a plan challenge today.
- The owner writes a comment while a step runs on their own computer under the same login. It could
  be taken for the team's. This can only hide a missing `spec`, `bug-repro` or `plan` comment, not a
  missing review.

**Simpler ways**

- Only tell the team to write text to a file first. Smaller, but it depends on Claude following it,
  and on #181 nobody saw that something was refused. The skills' own instructions stay unchanged.
- Only add the check, and leave the guard as it is. The owner would then be told about each failure,
  but the failures would go on.
- Use a full shell parser. That is a new dependency for a small part of its use, and would need a
  decision record.

## Promises

1. After a step that Claude finished, the harness looks only at what this run left: comments posted
   after it started, the findings it added, and the PR or commit there now.
2. A comment that holds only a hidden line is no result. On #181 the spec step left just that.
3. A missing result, or a review comment that names another number of findings than it added, makes
   the run record `error`. The findings an unfinished review added are taken back.
4. One comment says what is missing, the team's last message, the branch with pushed work, and how to
   carry on. The pipeline does not post a second one for the same stop.
5. When the pipeline stops after a step that left no comment, its message shows the team's last
   message and names no comment.
6. After such a stop, `/run-next` runs the same step. The `spec` and `bug-repro` skills say to go on
   from the branch the harness's comment names.
7. Text in single quotes, and in a heredoc with a quoted marker, is not read for command
   substitution or for separators when its program only passes text on: `gh`, `git commit`,
   `git tag`, the harness's own commands, `echo`, `printf` and `cat`.
8. For every other program, and for a command with a quote the guard cannot follow (an unclosed one,
   `$'...'`, or a quote after an unquoted `#`), today's rules apply unchanged.
9. The checks for secrets, approvers' commands, the role and the sign-in still read the whole
   command, quoted text included.
10. A heredoc starts only where the shell would start one: not in quotes, not in a comment and not
    after a backslash.
11. The code in `eval` and in a git alias on the command line is checked like the code of `bash -c`.
12. The reason for a blocked substitution says how to pass the text.

## Changes

- `core/step_result.py` (new): which result each step must leave, and the messages. It gets the
  comments and findings and does not read GitHub.
- `services/step_result.py` (new): reads what the run left, takes back the findings of an unfinished
  review, finds the pushed branch, and posts the comment.
- `services/around_step.py`: remembers the latest comment and the findings before each of these steps,
  and runs the check after the step's own check. The comment the harness writes before a bug check is
  not counted.
- `services/run_step.py`: hands the last message to the check. `core/outcome.py`: whether the owner
  was already told. `services/pipeline_run.py`: no second comment, and promise 5.
- `core/github.py`: the call that lists the PRs closing an issue moves to the part every step may use.
- `core/markers.py`, `skills/bug-check`: the bug check's comment gets a hidden line, as the other
  reviews have.
- `core/pipeline.py`, `services/pipeline_plan.py`: the three messages that say "Read its comment".
- `core/shell_text.py` (new): follows the quotes of a command and splits it into its parts.
  `core/heredoc.py` and `core/guard.py` use it. `core/guard.py` is already over the file limit with a
  reason on record, and does not get longer.
- `skills/spec`, `skills/bug-repro`: promise 6.
- `docs/system/`, the product rows of this spec, CHANGELOG.
- No new dependency and no new architecture decision.

## Tests

- AC1, AC12, Promise 1: each of the nine steps with its result is ok and gets no extra comment; an
  older comment or walkthrough from an earlier run does not count.
- AC2, Promise 2: each of the nine steps with nothing; the spec step with only a hidden line; the
  pipeline does not start QA after an empty review.
- AC3, Promise 3: 3 named and 1 added, 0 named and 1 added, both equal; the findings are taken back
  and the owner's rulings stay.
- AC4, Promise 4: the exact comment, with and without a branch; exactly one comment in the pipeline and
  by hand.
- AC5: a token in the last message, a long one, none.
- AC6, Promise 6: the next move after the stop is the same step. That the team goes on from the branch
  can only be seen in a real run, so the test reads the skills.
- AC7, Promise 5: every pipeline stop after a silent step; no message says "Read its comment".
- AC8, Promise 7: a table of texts (backtick, `$(`, `;`, `&`, `|`, `>`, line breaks, an apostrophe in a
  heredoc) for each program on the list and each role.
- AC9, Promise 8: the same texts unquoted, in double quotes, in `<<EOF`; mixed quotes; an escaped
  quote; `$'...'`; an unclosed quote; an apostrophe in a comment line before a substitution; a program
  that is not on the list. All blocked.
- AC10, Promise 9: a secret, an approvers' command, a role change and a sign-in change in quoted text;
  `bash -c`, `python -c` and `bash <<'EOF'`; quoted text piped into a shell.
- AC11, Promise 12: the exact reason.
- AC13, Promise 10, Promise 11: the four forms of the spec, for merge, approve and a write to a
  protected path. Each command is also run in a real shell with a harmless program in its place, so
  that the test shows the shell does run it.
- All tests of the guard that exist today pass unchanged. Any that has to change is named in the PR.

## Risks

- The guard is best effort: a script the team writes and then runs is still not read. This plan does
  not change that.
- AC6 depends on Claude following its instructions.
- `/approve-spec` and the other approvers' commands stay blocked in any text, so a review that quotes
  one is still refused. The harness now reports that, where before it was silent.

## Non-behavioural criteria

- [ ] Lint, format, types, import layers and tests pass in CI.
- [ ] At least 80% of changed lines covered.
