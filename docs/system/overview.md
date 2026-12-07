# System overview

Status: planned (ADR 0001). Update each section to `built` in the PR that delivers it.

## Parts

One repository, released under one tag `vX.Y.Z`, holds three parts:

| Part | Where | Delivered to a project by | Status |
|---|---|---|---|
| Claude Code plugin: agents, skills (`/vidhi:<step>`), hooks | `agents/`, `skills/`, `hooks/`, `.claude-plugin/` | marketplace `vidhi` pinned in the project's `.claude/settings.json` | planned |
| Python CLI: `harness-step`, `harness-hook`, `harness-ledger`, `harness-metrics`, `harness-walkthrough-check`, `harness-test-guard`, `harness-rules`, `harness-doctor` | `src/vidhi/` | `uvx --from` the plugin folder locally; the pinned checkout in Actions | planned |
| Reusable workflows: `review`, `walkthrough`, `test-guard`, `step`, `metrics` | `.github/workflows/` | `uses: rsoman/vidhi-ai/.github/workflows/<x>.yml@vX.Y.Z` from thin callers | planned |
| Generic rules: core and per language (Python, TypeScript with React) | `rules/` | resolved with the project's `.harness/rules/` by `harness-rules` | planned |

## What stays in each project

`.claude/settings.json` (marketplace pin, `enabledPlugins`), `.harness/project.toml` (paths, roles,
caps, languages, `vidhi_version`), `.harness/rules/`,
workflow callers, issue forms, secrets (`CLAUDE_CODE_OAUTH_TOKEN`, `VIDHI_AGENT_KEY`), variables
(`HARNESS_OWNER`, `VIDHI_AGENT_APP_ID`), and all data: ledger and run records on PRs, metrics file.

## How one step runs

```mermaid
flowchart LR
  owner[Owner or workflow] -->|harness-step spec 12| step[harness-step]
  step -->|reads| cfg[.harness/project.toml]
  step -->|mints token, local runs| app[Agent GitHub App on the project]
  step -->|claude -p /vidhi:spec, HARNESS_ROLE, caps| cc[Claude Code with vidhi plugin]
  cc -->|every tool call| guard[harness-hook guard]
  cc -->|loads rules| rules[harness-rules show role]
  cc -->|posts and pushes as App| gh[GitHub issue or PR]
  step -->|run record| gh
```

In Actions the job mints the App token with `actions/create-github-app-token` and passes it to
`harness-step` (ADR 0001 section 6).

The guard lets everything through when `HARNESS_ROLE` is unset (the owner's own sessions) and
blocks, failing closed, anything outside the role's areas, anything in the floor (`.harness/`,
`.claude/`, `.github/`, `CLAUDE.md`, `.env*`) or the project's `forbidden` list, merges and
approvals.

## Versions in a project

Three places name the version and `harness-doctor` checks they match: the marketplace `ref` in
`.claude/settings.json`, every `@vX.Y.Z` in workflow callers, and `vidhi_version` in
`.harness/project.toml`.
