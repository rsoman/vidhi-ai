# Plan 059: The GitHub interview updates the same issue, technical design

Technical plan for `specs/059-the-interview-updates-the-same-issue.md`.

## The main choice

Today `/create` starts a Claude run that re-types the draft into a new issue. After this, the harness
code does `/create` with no Claude run, from the draft comment that the owner saw.

- The product owner writes the draft as a file (`issues`: title, labels, milestone, body;
  `questions`) in a folder the harness makes for this run and names to the skill. It uses the Write
  tool, so a command word in a body is not stopped by the tool guard.
- After a run that ended well, the harness reads the file, checks that the issue is still open with
  `interview` on, and posts one draft comment. No file means an ordinary question run.
- The visible text of that comment is the data. A hidden line holds only titles, labels, milestone,
  question count, the length of each body and a check sum. `/create` cuts the bodies out by length.
  Nothing is hidden or encoded, so secret masking and the size limit work as for any comment.

## How it can fail

- A bad draft (not exactly one of `feature` and `bug`; a label the harness owns, such as `ready`,
  `interview` or `ai:*`; an unknown label or milestone; too long for one comment). No draft is posted;
  a comment says what is wrong, and the next answer starts another run.
- The model posts a "draft" itself or copies an old one. The guard refuses a team command that holds
  the draft line, and after each run the harness breaks that line in any comment the run added.
- `/create` is sent while the draft run is still going. It counts only when its comment is newer than
  the draft comment.
- `/create` stops half way. The order is: copy of the first text (naming the draft used; numbered
  parts when long), each extra issue (hidden line in its body, found among the issues the App
  opened), title, body, labels added and removed one by one, milestone, question count, last comment
  with a "done" line, `interview` off last. Each part is skipped when already there.
- A create is "in progress" when a copy exists for the current draft, newer than the last time
  `interview` was added, with no "done" line. Then only `/create` acts. A later interview on the same
  issue starts clean.
- The job is killed. A last workflow step runs on failure or cancel, only for an approver's event. It
  posts "Not finished" for `/create`, and a run record with unknown usage only when a run died and
  left no record of its own.
- `ready` and `interview` added together. Only the interview job removes labels. The pipeline side
  only refuses to queue an issue that has `interview`. The interview job also runs on `ready` when
  `interview` is on, and takes its turn per issue.
- Hidden harness lines in copied or drafted text are broken in comments, so they count for nothing.

## Simpler ways

- Let the model edit the issue, as today. Fewer lines of code, but the text can differ from what was
  approved, command words make the guard refuse every try, and resume after a failure depends on the
  model. Not chosen.
- Read the visible draft comment back instead of hidden data. A body that holds the same separators
  would be cut wrongly. Not chosen.

## Promises

1. `/create` starts no Claude run; title and body are cut from the newest harness draft comment.
   Secrets are masked in title and body, as in every post.
2. The first title and body are in one or more comments before the issue changes.
3. A second `/create` uses the same draft and repeats no finished part.
4. While a create is in progress, other comments start nothing.
5. A draft line written by the model never counts.
6. An issue with `interview` is never queued; one with `ai:pipeline`, `ai:queued` or `ai:running`
   never gets an interview.
7. Only an approver's own issue is interviewed.
8. A draft never adds a label the harness acts on.
9. The weekly metrics count every `step=issue` record on a closed issue, from the terminal or GitHub,
   with run time 0.

## Changes

One PR.

- `core/interview_draft.py` (new): the draft file and its checks, the draft comment, reading it back.
- `services/interview_create.py` (new): the parts of `/create` and the failure message.
- `services/interview.py`, `core/interview.py`: the author check, the label rules, which comment
  counts as the draft (the "something said after it" rule changes for harness messages), posting the
  draft, `/create` without a run.
- `services/pipeline.py`: no queueing of an issue with `interview`.
- `core/guard.py`: refuse the draft line in a team command.
- `adapters/github_issues.py`: change title and milestone; list milestones, labels and the App's
  issues. `core/github.py`: the interview's protocol gains these.
- `cli/pipeline.py`, `.github/workflows/step.yml`: the `ready` trigger and the last step
  (`harness-pipeline interview-failed`).
- `services/metrics_interview.py`, `services/metrics.py` (does not grow): promise 9.
- `skills/issue/SKILL.md` (write the file, no `--create`, one draft for a split line, no questions
  line), `skills/spec/SKILL.md` (the issue body holds over earlier comments).
- `core/commands.py`, product and system pages, setup guide, CHANGELOG.

No new dependency and no new architecture decision.

## Reading of the spec (please check)

- **AC10, unknown figures:** a run with unknown usage is counted in `runs_usage_unknown`, and the
  known runs are still summed, as for every other run. Blanking them would also hide the cost of the
  build.
- **AC10, proof row:** "repeat with one run record deleted" cannot work, because nothing is left to
  notice. I change the row to "cut off a run". The criterion does not change.
- **AC10:** if GitHub kills a job without running the last step, the figures are too low and nothing
  says so. I cannot close that gap.
- **Spec 026 AC10:** `/create` is no longer a run, so it leaves no run record.
- **AC8:** "work has started" is read from the pipeline labels. A step you ran by hand, with an open
  PR and no label, is not noticed.

## Tests

- AC1: command words, hidden lines and a secret in the line and the draft; no Claude run.
- AC2: a body at GitHub's limit, in numbered parts, nothing lost.
- AC3: `bug` against `feature`, other labels, a harness label refused, milestone named and not.
- AC4, AC12: the last comment; the skill and guide texts.
- AC5: two drafts; a bad file posts no draft.
- AC6, AC7: the fake refuses each part in turn, then succeeds; nothing doubled; a second interview.
- AC8: `ready` on an interview issue, `interview` on a ready and on a started issue, both orders.
- AC9: an outsider's issue; a comment after the update; an early `/create`.
- AC10, AC11: metrics rows with GitHub records, two PRs, an unknown record, one question line.

## Not verified

The GitHub interview has never run on GitHub. Tests use fakes; your run on #214 is the first real one,
and it can only happen after the merge.
