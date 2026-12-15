# Plan 004: Independent review on GitHub, technical design

Technical plan for `specs/004-review-on-github.md`. The spec says what and why; this plan says
how. The new decisions (trigger, token, limits, clean-up) are ADR 0005. Tests are tagged
`spec004_ACn`.

This plan is a change record. The current design lives in `docs/system/`.

## Facts this design depends on

Checked on 2026-12-15.

- Labels and issue comments accept a token with "Issues" or "Pull requests" write
  ([labels](https://docs.github.com/en/rest/issues/labels),
  [comments](https://docs.github.com/en/rest/issues/comments)). So the review's token needs only
  `pull-requests: write`, and that token can also change labels.
- `actions/create-github-app-token` (major version 3, `action.yml` on its main branch) takes
  `app-id` (deprecated for `client-id`), `private-key`, `permission-<name>` inputs, and outputs
  `token` and `app-slug`. Latest majors read from each action's `package.json`: checkout 7,
  setup-node 7, upload-artifact 7.
- Workflow artifacts can be downloaded by anyone signed in with read access to the repository
  (spec 004 Decisions), which on a public repository is everyone.
- **Not verified here** (no runner in this session): Claude Code's exact message for a refused
  OAuth token; whether `--plugin-dir` and the marketplace pin both load the plugin on a fresh
  runner; that `npm install --global @anthropic-ai/claude-code` is still the right install. The
  first review in a project checks each.

## Contract

### `harness-review` (new console script, `vidhi.review`)

```
harness-review decide --pr N      # GITHUB_EVENT_NAME, GITHUB_EVENT_PATH, GITHUB_TOKEN,
                                  # VIDHI_AUTO_REVIEW; writes action=review|fork-note|skip
harness-review settings           # CLAUDE_CODE_OAUTH_TOKEN, VIDHI_AGENT_KEY, VIDHI_AGENT_APP_ID,
                                  # HARNESS_OWNER: names each missing one, exit 1
harness-review fork-note --pr N   # GH_TOKEN (App), VIDHI_AGENT_SLUG
harness-review run --pr N         # in the PR's checkout: GH_TOKEN/VIDHI_AGENT_TOKEN, slug,
                                  # CLAUDE_CODE_OAUTH_TOKEN, HARNESS_OWNER, VIDHI_PLUGIN_DIR,
                                  # VIDHI_TRANSCRIPTS_DIR, VIDHI_REPO_PRIVATE,
                                  # VIDHI_STEP_TIMEOUT_MIN, VIDHI_DEFAULT_BRANCH
```

Exit 0 ok or nothing to do, 1 refused or failed, 2 usage.

### Notes on the PR

Each starts `<!-- vidhi-review-note kind=fork|refused|unfinished -->`. Only a fork note from a
trusted account counts as already posted.

### Run record additions

A run on GitHub adds `ran_on=github run=<encoded link>` and the summary line says "Ran on GitHub:
<link>." The transcript pointer is `artifact:<file>` (private) or `not-kept:public-repository`
(public, with the reason in the summary). Records from the owner's computer are unchanged.

## Changes

- `vidhi.review` (new): `decide`, `missing_settings`, `post_fork_note`, `TimedClaude`,
  `review_on_github`, `place_from_env`, `use_default_branch_settings` (owner decision
  2026-12-15: `.harness/` and `.claude/` come from the default branch), and the CLI.
- `vidhi.step`: `run_step` takes `plugin_dir` and `place` (`RunPlace`); `run_claude_process`
  returns `ClaudeOutput` (output, error text, timed out) with an optional time limit;
  `result_message` is public (was `_result`).
- `vidhi.runrecord`: `RunDetails` gains `ran_on` and `run_url`, and a summary for GitHub runs.
- `vidhi.github`: `PullRequest` gains state, merged, draft, head and base repositories;
  `GitHubError.status`; `LabelEvent`; `ReviewGitHub` with `remove_label`, `label_events`,
  `delete_comment`.
- `vidhi.ghsettings`: `VIDHI_AGENT_APP_ID` required (numeric), `VIDHI_AUTO_REVIEW` optional,
  `REQUIRED_SECRETS` = the two review secrets, each naming `review.yml`.
- `vidhi.setupcmd`: both GitHub paths end with what the owner sets by hand (App ID, secrets).
- `.github/workflows/review.yml` and `project-template/.github/workflows/vidhi-review.yml` (new),
  both stamped by the release script.
- Setup guide step 3, step 6, step 7, "Reviews on GitHub" and troubleshooting.

No new dependency.

## Checks

- C1 (AC1, AC5, AC7) `decide` is a pure function of the event, the PR and the switch.
- C2 (AC6) forks: a head repository other than the base repository, or none.
- C3 (AC11) label changes are undone by actor from the issue events after the run's start index.
- C4 (AC12, AC15) the ledger is restored by comment id and text, or deleted when new.
- C5 (AC14) settings are named by kind and name; the App ID must be digits; no value printed.
- C6 (AC16, spec 003 AC4) every `vars.X` and `secrets.X` a workflow reads is in `ghsettings` and
  the guide's table.

## Non-behavioural criteria

- [x] Lint, format, types and tests pass locally (`ruff`, `pyright`, `pytest`, coverage 93%).
- [ ] First run in a project (Vaikhari): record the four unverified points above.
