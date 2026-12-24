# 0005: The review workflow on GitHub: trigger, token, limits and clean-up

- **Status:** accepted (by merging the PR that added it), amended by 0008
- **Date:** 2026-12-15
- **Supersedes:** none. Amends ADR 0001 section 5 for `review.yml` (its inputs and caller
  trigger) without editing it.

## Context

Spec 004 (issue #19) has every PR in a project reviewed on GitHub through a reusable
`review.yml`, called from a thin caller, under the project's pinned version, with the same step,
rules and limits as `harness-step review` on the owner's computer. ADR 0001 section 5 sketched
the interface: inputs `pr`, `max_turns`, `agent_app_id`; secrets `CLAUDE_CODE_OAUTH_TOKEN`,
`VIDHI_AGENT_KEY`; caller trigger "PR opened, ready, `re-review` label". Building it raised
choices the sketch did not settle:

- A fork's PR must get a note (AC6), but a `pull_request` run for a fork gets no secrets and a
  read-only `GITHUB_TOKEN`, so it cannot post anything.
- The turn cap must be the project's own (AC8), so a workflow input for it would let the two
  places disagree.
- GitHub gives one token the right to comment and to change labels: the labels and comments
  endpoints both accept "Issues" or "Pull requests" write
  ([labels](https://docs.github.com/en/rest/issues/labels),
  [comments](https://docs.github.com/en/rest/issues/comments)). AC11 lets the review change only
  the re-review label.
- A review that stops at its time limit or turn cap must record no findings (AC12), but the
  reviewer may have written to the ledger before it stopped.

## Options considered

1. Caller on `pull_request`: the PR's own caller file runs; forks get no secrets, so no note is
   possible (AC6 fails), and a PR can change how it is reviewed.
2. Caller on `pull_request_target`: runs the default branch's caller with the project's secrets
   and a writeable token; safe only if a fork's code is never checked out or run. Chosen.
3. Turn cap as an input (ADR 0001's `max_turns`), or from `[caps] review` in the project's
   settings as harness-step reads it. The settings: one place, the same locally and on GitHub.
4. Labels: block label commands in the guard for the reviewer, or undo the agent's label changes
   after the run. The guard has no notion of the step (the lead engineer must label in
   `vidhi:bug`), and a shell or `gh api` call can always be phrased another way; undoing is exact,
   because GitHub's issue events name who changed each label.

## Decision

- **Caller** (`project-template/.github/workflows/vidhi-review.yml`): `pull_request_target`
  types `opened`, `ready_for_review`, `labeled`, plus `workflow_dispatch` with a PR number for a
  review by hand. Permissions: contents and pull-requests read. It passes `approvers`,
  `agent_app_id`, `auto_review` (the variable `VIDHI_AUTO_REVIEW`) and the two secrets by name.
- **Inputs:** `pr`, `approvers`, `agent_app_id`, `auto_review`. No `max_turns`: the cap is
  `[caps] review` in `.harness/project.toml`.
- **Jobs:** `decide` (vidhi checkout only; `harness-review decide` reads the event and the PR with
  the read-only token), then either `fork-note` (posts the note as the agent App; the fork's code
  is never checked out) or `review`. `review` checks the settings by name, mints the App token,
  checks out `refs/pull/<n>/head` without stored credentials, installs Claude Code from npm, and
  runs `harness-review run`, which calls `run_step("review", ...)` with `--plugin-dir` pointing at
  the vidhi checkout.
- **Concurrency:** `review` job group `vidhi-review-<repository>-<pr>`, `cancel-in-progress:
  false`. GitHub keeps at most one pending run per group, so a third request replaces a waiting
  second one; one review after the running one is what AC3 needs.
- **Token:** `actions/create-github-app-token@v3` with `permission-contents: read`,
  `permission-pull-requests: write`, `permission-issues: read`. It can read code and comment, not
  push or change files or workflows. `app-id` is the input it takes for the App ID (the action
  marks it deprecated in favour of `client-id`; switching means a new variable, so it waits for a
  release that needs it).
- **Labels:** `harness-review` takes the re-review label off before Claude starts, and afterwards
  undoes, newest first, every label change the agent App made during the run. Changes by people
  stay, and so do `ai:disputed` and `ai:stuck`, which `harness-ledger` sets under its own rules
  with the same token.
- **Unfinished runs:** Claude has 45 minutes (`VIDHI_STEP_TIMEOUT_MIN`), the job 60. A run stopped
  at the time limit, at the turn cap, refused by Claude, or ended without a clean result gets the
  ledger comment put back as it was (or deleted if the run created it). The time limit and turn
  cap leave a note naming the re-review label.
- **Settings from the default branch** (owner decision 2026-12-15, on PR 43): before anything
  else, `harness-review run` replaces the checkout's `.harness/` and `.claude/` with the default
  branch's (from `origin/<default branch>`; a folder the default branch lacks is removed). A
  person's PR therefore cannot loosen its own review's rules or caps, or add a Claude Code hook
  that runs with the tokens. The PR's code, tests and docs are what is reviewed.
- **Versions:** the review then runs `harness-doctor`'s file check; any problem refuses the review
  with a note. A PR that moves the project to another harness version is refused on GitHub
  (its callers name the new version, the default branch's settings the old one); the owner
  reviews it on their computer with `harness-step review <pr>`.
- **Transcripts:** in a private repository the masked transcript is uploaded as a run artifact,
  90 days, and the record points at `artifact:<file>`. In a public one nothing is written, and the
  record says `not-kept:public-repository` (owner decision 2026-12-15, spec 004 AC18).

## Consequences

- The first workflow that needs GitHub secrets: `CLAUDE_CODE_OAUTH_TOKEN` and `VIDHI_AGENT_KEY`,
  plus the variable `VIDHI_AGENT_APP_ID`. The setup guide, `harness-doctor --github` and the
  upgrade notes name them; `harness-init` never sets a secret.
- `pull_request_target` means a change to the caller takes effect only after it reaches the
  default branch, and the setup PR itself is not reviewed on GitHub.
- Unverified until the first run in a project, each to be recorded in the plan when seen: the
  plugin loads once (from `--plugin-dir`) and not again from the marketplace pin; the SessionStart
  hook installs the launcher into the plugin data folder on a fresh runner; Claude Code from npm
  runs headless with `CLAUDE_CODE_OAUTH_TOKEN`; the messages a refused token prints match
  `harness-review`'s pattern.
- Undoing label changes is after the fact: for a moment the agent's label is on the PR and other
  workflows may see it.
