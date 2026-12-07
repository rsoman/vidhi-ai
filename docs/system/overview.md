# System overview

Status: partly built. Update each section to `built` in the PR that delivers it.

## Parts

One repository, released under one tag `vX.Y.Z`, holds three parts:

| Part | Where | Delivered to a project by | Status |
|---|---|---|---|
| Claude Code plugin: agents, skills (`/vidhi:<step>`), hooks | `agents/`, `skills/`, `hooks/`, `.claude-plugin/` | marketplace `vidhi` pinned in the project's `.claude/settings.json` | planned |
| Python CLI: `harness-hook`, `harness-test-guard`, `harness-rules` | `src/vidhi/` | `uvx --from` the plugin folder locally; the pinned checkout in Actions | built (port PR 2); not yet wired into a plugin |
| Python CLI, still to port: `harness-step`, `harness-ledger`, `harness-metrics`, `harness-walkthrough-check`, `harness-doctor` | `src/vidhi/` | as above | planned |
| Reusable workflows: `review`, `walkthrough`, `test-guard`, `step`, `metrics` | `.github/workflows/` | `uses: rsoman/vidhi-ai/.github/workflows/<x>.yml@vX.Y.Z` from thin callers | planned |
| Rule resolution (`vidhi.rules`) | `src/vidhi/rules.py` | `harness-rules show <role>` | built (port PR 2) |
| Generic rule files: core, per role, per language (Python, TypeScript with React) | `rules/` | resolved with the project's `.harness/rules/` | planned (port PR 7) |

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

## Guard (built, port PR 2)

`vidhi.guard.decide(role, tool, input, project)`; `harness-hook` wraps it and exits 0 or 2, never 1.
In order: no role allows everything; read-only tools pass; unknown roles are blocked; file writes
must be inside the role's areas and outside the floor, the project's `forbidden` and `owner_only`
lists; shell commands are checked best effort for writes into protected paths, command
substitution is always blocked, and `gh pr merge`, `gh pr review --approve`, merge or approve
calls through `gh api`, and `git push` to `main` or `master` are blocked for every role.

## Rule resolution (built, port PR 2)

Generic rules in the plugin's `rules/`: `core/*.md` for every role, `roles/<role>.md` for one role,
`languages/<lang>.md` for each language in the project's `[rules] languages`. The project's
`.harness/rules/` uses the same names: `<name>.md` replaces, `<name>.extra.md` is appended, both
is an error naming the rule, a language with no rule anywhere is an error. Output is sorted by
name, each rule headed `## <name> (<source>)`, followed by `rules-hash: <12 hex>`. The generic
folder comes from `VIDHI_RULES_DIR`, else `$CLAUDE_PLUGIN_ROOT/rules`.

## Settings (built, port PR 2)

`vidhi.project.load_project` reads `.harness/project.toml` (v1 schema plus optional
`[rules] languages`) and puts the floor ahead of the project's `forbidden` list.
`vidhi_version` and the approver list arrive with `harness-doctor` and the gates port.
