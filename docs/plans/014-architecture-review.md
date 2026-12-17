# Plan 014: Whole-codebase architecture review, technical design

Technical plan for `specs/014-architecture-review.md` (issue #47). Status: built in the PR that closes issue #47; not yet run on GitHub. The spec says what and why; this
plan says how. Tests are tagged `spec014_ACn`. No new dependency and no new decision record: it
uses the layers of ADR 0006 and the GitHub model of ADR 0005 (the agent App posts, the workflow
holds no rules).

This plan is a change record. The current design lives in `docs/system/`.

## Shape

The review is one more team step, `architecture-review`, run by the lead engineer on an **issue**
that is the report itself, like the issue-level steps (`issue`, `spec`, `bug`). So the run record
(cost, duration, model, transcript) lands on that issue with the code that already writes it
(AC16), and the lead engineer's guard (no file writes) already covers AC2 and AC3.

```
workflow_dispatch (approver)         harness-architecture-review start
   create report issue "in progress" -> run_step("architecture-review", issue)
   Claude reads the code, posts ONE draft comment on the issue
   harness: read-only check, validate the draft, drop findings with no evidence,
            write the report into the issue body (complete) or an unfinished notice
comment "/raise A2 A5" on a report    harness-architecture-review raise
   one issue per named finding, linked both ways; a second /raise of the same id answers with the
   issue it already made
merged PR, or a PR labelled "release" harness-architecture-review remind --pr N [--release]
   one comment on that PR when a review is due
```

All three run in one reusable workflow, `architecture.yml`, called by `vidhi-architecture.yml`.

## Decisions (each reversible; the owner is asked in the PR)

1. **Where the report lives:** a GitHub issue labelled `ai:architecture-review`, body = report
   (issue #47 asks for "an issue"). A review that did not finish edits the body to say so and closes
   the issue as not planned (AC17).
2. **How it starts:** the Actions tab ("Run workflow") on `vidhi-architecture.yml`. The job checks
   `GITHUB_ACTOR` against the approvers and refuses with "only approvers can start an architecture
   review" (AC1). From the owner's own computer too: the actor is the
   login of the owner's token, the report is still posted by the agent App minted from the local
   key.
3. **"A release is being prepared"** (AC4) is read as: a PR that gets the label `release`. The
   spec does not say how a project marks it; this is the cheapest signal GitHub gives without a new
   setting. The previous release is the latest published GitHub release; none means the whole
   history counts.
4. **Every 10th merged PR** (AC4): a merged PR reminds when its position among the PRs merged since
   the last complete report (ordered by merge time, then number) is a multiple of N. This does not
   depend on when the job runs, so two PRs merged together cannot both skip or both remind.
   N is `[architecture-review] remind_after` in `.harness/project.toml`, default 10.
5. **What "every source file" is** (AC5, AC8): tracked files with a code suffix (`SOURCE_SUFFIXES`
   in `core/architecture_review.py`), not docs, lock files or data. The harness lists them
   (`harness-architecture-review files`) and the report states how many it read of that count and
   names the ones it did not. The harness checks the count and the list are consistent; it cannot
   prove a file was read.
6. **Finding with no evidence** (AC11): dropped by the harness, and the report ends with a line
   naming what was dropped. Failing the whole run for one weak finding would waste the cost.

## Changes after the plan review

- The skill does not post with `gh` (the tool guard blocks backticks, `$(` and owner-command words
  anywhere in a command). It pipes the report to `harness-architecture-review draft <issue>`, which
  posts the draft comment as the agent App. The skill says: no backticks, no `$(`, no owner command
  in the text.
- The harness accepts a draft only from a trusted account, newest after the placeholder.
- `start` refuses unless the workflow runs on the default branch, and checks
  `GITHUB_TRIGGERING_ACTOR` (a re-run keeps the first actor in `GITHUB_ACTOR`), before any token is
  minted. A cleanup job (as in the pipeline workflow) marks a review that died as unfinished.
- The release label counts only when an approver applied it (label events), like the screens label.
- The reminder names the approvers with an @mention, since a comment alone notifies nobody.
  "Since the last review" counts from the report's creation time.
- `/raise` accepts only a report issue authored by a trusted account, and quotes the finding
  with `@`, `#N`, harness markers and owner commands neutralised.
- The workflow's App token gets `checks: read` and `actions: read`; the skill reads the default
  branch head's check runs and says in the Checks section when it could not.
- Finding ids stay fixed when a finding is dropped. The one-or-two-sentence verdict is checked
  approximately (at most 400 characters and 3 lines); this is stated in the docs.
- `source_files` leaves out the guard's secret files. A default turn cap of 80 for the step.
- `RAISE.takes_ids` is False (finding ids of the other commands are `R`, `T`, `Q`).
- Files the tests force: `test_release.py` STAMPED, `test_team_files.py` callers and skill rules,
  `test_doctor.py` count, `pyproject.toml` script. Team files do not cite spec or ADR numbers.

## Contract

### Report (what the skill writes and the harness checks)

```
## Verdict            one or two sentences
## Coverage           "Read N of M source files." and, when N < M, "Not read: a, b"
## Checks             what the project's own checks said on the default branch (free text)
## Parts              table: Part | Purpose | Layer | Mixed (yes/no)
## Findings           ### A1: title      (ids A1, A2... in this report, biggest first)
                        - Impact: high|medium|low   - Files: a, b    - Breaks: rule or ADR
                        - Evidence: ...             - Confidence: high|medium|low
                        - Cost: S|M|L, a few words  - Status: new | still open (was #N A3)
## Keep               up to 5 bullets
## Since the last review     (only when an earlier complete report exists)
                        - A1: fixed | still open
## Draft architecture page   (only when the project has no architecture page)
```

The harness adds the first line:
`<!-- harness-architecture-review v1 project=<id> state=complete files=<M> previous=<n> -->`
(`state=running|complete|unfinished`; `previous` only from the second review). The agent's draft
is a comment that starts `<!-- harness-architecture-report v1 project=<id> -->`.

### Commands (`harness-architecture-review`, new console script)

| Command | Reads | Does |
|---|---|---|
| `start` | `GH_TOKEN` (agent App), `GITHUB_REPOSITORY`, `GITHUB_ACTOR`, `HARNESS_OWNER`, Claude settings as `harness-pipeline run` | AC1 to AC3, AC5 to AC13, AC16, AC17 |
| `files` | the checkout | prints the source files, one per line (the skill's list) |
| `remind --pr N [--release]` | token, repository, owner variable | AC4 |
| `raise` | `GITHUB_EVENT_PATH` | AC15 |

Exit 0 ok or nothing to do, 1 refused or failed, 2 usage (as the other commands).

### Owner command

`/raise A2 A5` joins `OWNER_COMMANDS` (so the guard blocks every role from posting it). It counts
only as the first line of an approver's own comment on a report issue.

### Settings

`[architecture-review]` in `project.toml`: `page` (default `docs/system/architecture.md`) and
`remind_after` (default 10, whole number of 1 or more; anything else is a settings error).

## Changes

- `core/architecture_review.py` (new, pure): `source_files`, `parse_report`, `check_report`,
  `drop_unevidenced`, `parse_raise`, `finding_block`, `reminder_due`, `release_due`, marker text.
- `core/steps.py`: `architecture-review` for `lead-engineer`; added to `ISSUE_STEPS`.
- `core/commands.py`: `RAISE`. `core/constants.py`: the label. `core/markers.py`: kinds
  `architecture-review`, `architecture-reminder`, `architecture-raised`.
- `core/project.py`: the two settings. `core/github.py`: `ArchitectureGitHub` protocol, `Report`
  issue data, `MergedPull`.
- `adapters/github_issues.py` (new, shared with the pipeline): read, list by label, create and
  update issues. `adapters/github_architecture.py` (new): merged
  PRs since a time, latest release time. `adapters/git.py`: `tracked_files`, `is_clean`.
- `services/architecture_review.py` (`start_review`), `services/architecture_remind.py`,
  `services/architecture_raise.py` (new).
- `cli/architecture_review.py` (new); `cli/claude_run.py` (new) takes the "build ClaudeRun from the
  workflow's environment" lines out of `cli/pipeline.py` so both use one copy.
- `skills/architecture-review/SKILL.md` (new); `agents/lead-engineer.md`; the generic rule
  `rules/roles/lead-engineer.md` gets the review's checklist.
- `.github/workflows/architecture.yml` and `project-template/.github/workflows/vidhi-architecture.yml`
  (new, stamped by the release script); `pull_request_target` is used for the PR events so the
  agent App's key is available for forks, and nothing from the PR is ever checked out.
- Docs: `docs/product/review-and-findings.md` REV-38 to REV-44 to built, `docs/system/*`,
  `docs/setup-guide.md`, `CHANGELOG.md`, spec status.

## Checks

- C1 (AC1) a login not in the approvers, or an empty approver list, gets the refusal and nothing is
  created on GitHub.
- C2 (AC2) the step's role is `lead-engineer`; its skill names no tool that writes.
- C3 (AC3) after the run the checkout must be clean and HEAD unchanged, else the review is
  unfinished with that reason.
- C4 (AC4) `reminder_due` on the rank rule; one comment per merged PR (marker found means skip);
  `release_due` compares the latest complete report's time with the previous release's.
- C5 (AC5, AC8) `check_report`: `Read N of M` with M equal to the harness's count, and N plus the
  names under "Not read" equal M, each name in the list.
- C6 (AC6) no page: first finding's title starts "Missing architecture page" and the draft section
  is present and not empty.
- C7 (AC7) the Checks section is present and not empty.
- C8 (AC9, AC10, AC11, AC12) verdict at most two sentences; parts table rows with a layer; findings
  have every field, impact never rises down the list, confidence is one of the three; keep has 1 to
  5 bullets.
- C9 (AC13) with an earlier report: every earlier id appears in "Since the last review" as fixed or
  still open, and every finding has a Status; without one the section is not required.
- C10 (AC14) nothing sets a status, label on a PR, or review decision: only the report issue, its
  comments, and issues made by `/raise` are written.
- C11 (AC15) `/raise A2`: one issue quoting the finding and linking the report; the report gets a
  reply naming it; a second `/raise A2` makes no second issue; an unknown id is named in the reply;
  a non-approver, or a comment with Claude's footer, does nothing.
- C12 (AC16) the run record is on the report issue (existing `run_step` behaviour; asserted).
- C13 (AC17) a failed or timed out run, no draft, a draft that fails `check_report`, or a dirty
  checkout leaves a body that says the review did not finish and why, with no findings, and closes
  the issue; the next review ignores it as the "last review".
- C14 workflows: the caller and `architecture.yml` use the stamped version, no `${{ }}` inside a
  `run:` line, every `vars.X` and `secrets.X` is already in `github_settings` and the guide.

## Known limits

- The workflow, the release label and `pull_request_target` are unverified until the first run in a
  project (no runner here).
- The read-only check compares `git status` before and after the run. If Claude Code or the plugin
  drops an untracked file into the checkout on a runner, every review would be marked unfinished;
  check this on the first run.
- The remind job counts only PRs merged into the default branch.
- One review at a time per repository; a second start waits (concurrency group, no cancel).
- The harness cannot tell which files Claude actually read; the Coverage section is the agent's
  statement, checked only for consistency.

## Non-behavioural criteria

- [ ] Lint, format, types, import-linter and tests pass in CI.
- [ ] At least 80% of changed lines covered.
