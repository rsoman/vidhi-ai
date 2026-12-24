# Plan 060: Run on a Claude subscription or an API key, technical design

Technical plan for `specs/060-api-key-or-subscription.md`. Decision:
`docs/adr/0010-subscription-or-api-key.md`.

## The main choice

One pure function says which sign-in a run has, from what is present, and every command that calls
Claude asks it once, before it changes anything. Only the chosen sign-in is given to Claude.

| Where | Present | Result |
|---|---|---|
| GitHub | token only | subscription |
| GitHub | key only | API key |
| Computer | token, no key | subscription |
| Computer | key, no token, saved sign-in check says `none` | API key |
| Computer | key, no token, check says a subscription | stop, both |
| Computer | key, no token, check fails or says anything else | stop, cannot tell |
| Computer | neither | as today: Claude Code uses its saved sign-in |
| GitHub | neither | stop, missing |
| Both | token and key | stop, both |

An empty variable counts as absent: GitHub passes an unset secret as an empty string, and today an
empty token is copied into the run.

The saved sign-in check runs `claude auth status` with the key and the token removed from the
environment and the same config folder a team run uses. With the key left in, it reports the key and
hides the sign-in (seen with 2.1.358). What it prints for a saved subscription is not yet seen; the
build records a real output from a signed-in computer as the test fixture.

## How it can fail

- A later Claude Code prints the status differently: the run stops with "cannot tell", never bills.
- A check made too late: `run_step` writes the ledger from owner commands before it builds the run's
  environment. The check goes before that, at the start of each command.
- A way into Claude that skips the check. All team runs build their environment in
  `services/team_env.py`; it takes the sign-in as an argument, so a caller cannot leave it out.
- A terminal step where the owner declines the key at Claude Code's prompt. With a status of `none`
  there is no other sign-in to fall back to, so Claude Code asks to sign in and no work happens.
- A key or a profile set in Claude Code's own settings (`apiKeyHelper`, `env`). The harness does not
  read those; this is as today and the guide says so.
- The key reaches the harness's test run. `red_check` asks for an environment with no Claude sign-in
  at all, which also keeps the subscription token out of that run (part of #218).
- Older workflow files do not pass the key on. The "missing" message names the workflow files.

## Simpler ways

- Pass both variables through and let Claude Code choose. A few lines, but the key wins silently.
  Not chosen.
- Skip the saved sign-in check and treat a key on the computer as the choice. Fewer lines, but it
  bills a signed-in subscriber who has a key for other tools. Not chosen.

## Promises

1. With a token and a key, no command that calls Claude changes anything or calls Claude.
2. Claude gets exactly one of the two, never an empty one.
3. The harness's own test run gets neither.
4. Both values are masked wherever the token is masked today.
5. A project with a token and no key behaves as today without a file change.
6. Each run record names `subscription` or `API key`; records written before this still parse.
7. A refused key, no credit or a reached spending limit stops the pipeline like a refused token.
8. No test and no CI job needs a real key.

## Changes

Two PRs, to keep each near 400 changed lines. Both are in the same release.

PR 1, the sign-in:

- `core/claude_sign_in.py` (new): the table above and its messages.
- `adapters/claude_cli.py`: the saved sign-in check; `minimal_env` passes the chosen one or none;
  one list of values to mask.
- `services/team_env.py`, `run_step.py`, `interactive_step.py`, `review.py`, `red_check.py`,
  `plugin_check.py` and the walkthrough and architecture review commands: ask once, say "This run
  uses your API key and is billed to it.", pass the choice on.
- `services/review.py`, `services/pipeline_run.py`: refused key and limit messages. The words for
  "no credit" and "spending limit" are not verified against a real key.
- `core/run_record.py`: the sign-in in the record.
- `docs/system/`, `docs/product/`.

PR 2, setting it up:

- `.github/workflows/review.yml`, `step.yml`, `architecture.yml`, our own callers and
  `project-template/`: the optional secret `ANTHROPIC_API_KEY`.
- `services/architecture_settings.py`, `services/github_settings.py`, `cli/setup.py`: exactly one of
  the two secrets.
- `docs/setup-guide.md`, `CHANGELOG.md`, `docs/system/`, `docs/product/`.

No new dependency.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.
