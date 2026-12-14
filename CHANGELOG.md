# Changelog

One version covers the plugin, the reusable workflows and the CLI (ADR 0001 section 7). In `0.x`,
a minor bump is a breaking change. Each section says what changed and what a project must do to
upgrade; `release.yml` publishes it as the GitHub release notes.

## 0.1.0

The first release: the harness v1 from Vaikhari, carried into its own repository (spec 001,
ADR 0001 section 9, port PRs 2 to 8).

### What it contains

- **Plugin `vidhi`**: five agents (product owner, designer, engineer, lead engineer, QA), one
  `/vidhi:<step>` skill per team step plus `/vidhi:run`, and hooks: the guard before every tool
  call, a refusal for team steps started without a role, and the always-on rules in agent runs.
  The hooks run through a launcher that the first session installs into the plugin's data folder.
- **Generic rules**: always-on, core (writing, readable code, code style, testing, review,
  delivery, decision records, security), one per role, and stack rules for Python and for
  TypeScript with React. A project replaces or extends any of them in `.harness/rules/`.
- **CLI**: `harness-hook`, `harness-rules`, `harness-step`, `harness-ledger`,
  `harness-test-guard`, `harness-secret-scan`, `harness-walkthrough-check`, `harness-metrics`,
  `harness-export` and `harness-doctor`.
- **Reusable workflows**: `test-guard.yml` (harness doctor, secret scan, frozen tests and
  protected paths) and `walkthrough.yml` (the `harness/walkthrough` status).
- **Gates**: only approvers named in the project's variable pass them, and never through a
  comment Claude posted.
- **Project template** and document templates (spec, plan, ADR, walkthrough).

### Upgrade

There is nothing to upgrade from. To adopt:

1. Copy `project-template/` into the project and fill in `.harness/project.toml`.
2. Set the repository variable `HARNESS_OWNER` to the approvers' GitHub logins, comma-separated.
3. Create the project's agent GitHub App (Contents, Issues and Pull requests read and write, no
   Workflows), install it on the project, store its key as the secret `VIDHI_AGENT_KEY` and its
   App ID as the variable `VIDHI_AGENT_APP_ID`, and set `VIDHI_AGENT_SLUG`.
4. Make sure `uv` is on PATH for everyone who runs Claude Code in the project.
5. Mark `harness/walkthrough` and the test guard as required checks, and protect the default
   branch (changes only through a PR, one approval, only the owner on the bypass list).
6. Run `harness-doctor` in the project.
