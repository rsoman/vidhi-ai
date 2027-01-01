# 0003: Amendments to ADR 0001 made during the port

- **Status:** accepted (by merging the PR that added it), amended by 0015
- **Date:** 2026-12-14
- **Supersedes:** none. Amends ADR 0001 sections 2, 3, 4, 5, 6 and 9. Where the two disagree, this
  record wins.

## Context

ADR 0001 was accepted on 2026-12-07 by merging PR #1. During the port (PRs 2 to 8) the owner made
further decisions in PR reviews, and those PRs wrote them into ADR 0001 in place. An accepted
record is never edited (`docs/adr/README.md`), so PR #16 put ADR 0001 back to its accepted text
and moved every later decision here. Each one below was already approved by the owner on the date
it gives, and is already built; this record only puts it in the right place.

## Options considered

1. Leave the edits in ADR 0001: one place to read, but an accepted record no longer says what was
   accepted, and the history of a decision is lost.
2. One new ADR per decision: exact, but nine small records for decisions that all amend the same
   one.
3. One record of amendments, by section of ADR 0001: the accepted text stays as accepted, and the
   later decisions are read in one place. Chosen.

## Decision

### ADR 0001 section 2 (plugin and hooks)

- **Rule folder named `stack/`, not `languages/`** (owner review of PR 3, 2026-12-07). The layout
  line `languages/` is `stack/` (`python.md`, `typescript-react.md`): languages and frameworks.
  See section 4 below.
- **No unguarded team step** (spec 001 AC29, AC30; owner review of PR 4, 2026-12-07). An unset
  role means a person's own session, so a team step must never run without one. A plugin
  `UserPromptExpansion` hook, matched on the `vidhi:` command names, blocks the expansion when
  `HARNESS_ROLE` is unset and tells the person to use `harness-step`. Each step skill also checks
  the role in its first command, so the refusal holds if the hook does not fire. `harness-step`
  sets `HARNESS_ROLE` from the step it runs and overwrites any value in the environment. Rejected:
  an explicit `HARNESS_ROLE=owner` with unset meaning read-only, because the owner's shell profile
  would pass `owner` to any step started from it, and every person would need the variable on
  every machine.
- **Hook launcher instead of `uvx` on every call.** Measured on Windows by the owner
  (2026-12-07): 4.34 s for the first `uvx` call, 0.67 s cached, on every tool call. So ADR 0001's
  fallback is adopted (owner, 2026-12-14; built in port PR 7): the `SessionStart` hook, still
  started through `uvx`, installs the package once into `${CLAUDE_PLUGIN_DATA}/venv-X.Y.Z`, and
  the guard and `UserPromptExpansion` hooks call `venv-X.Y.Z/Scripts/harness-hook.exe` directly,
  with `onFailure: block`. On Linux and macOS that path is a link to `bin/harness-hook`, so one
  exec-form path works on every OS. Measured on Windows after the change (owner, 2026-12-14):
  6.6 s for the one-time install, 0.23 s for each hook call. ADR 0001's guard example shows the
  first design; the shipped `hooks/hooks.json` is the source of truth, and the details are in
  `docs/system/technical-design.md`.

### ADR 0001 section 3 (project settings)

- **`[paths] secrets`** (new): more secret files, added to the harness's own list.
- **`[rules] stack`** replaces `[rules] languages`: `stack = ["python", "typescript-react"]`, and
  only these rules load.
- **Secrets** (spec 001 AC25 to AC28, owner review of PR 3, 2026-12-07). Reading is guarded too,
  not only writing.
  - The harness's own secret list is `.env`, `.env.*`, `*.env`, `.envrc`, `*.pem`, `*.key`, SSH
    key names, `.git-credentials`, `.netrc`, `.ssh/`, and the GitHub CLI's config folder
    (`~/.config/gh/`, on Windows `%APPDATA%\GitHub CLI\`), matched without regard to case. Env
    templates (`.env.example`) stay readable. `[paths] secrets` adds to the list and cannot
    remove from it.
  - For a role, the guard blocks the Read and Grep tools and any shell command that names a secret
    path, read-only commands and inline code included. Glob only lists names, so it is not
    checked. A broad search over a folder can still open a secret inside it; the next three
    layers are the backstop.
  - `harness-step` starts Claude with a minimal environment: the App token as `GH_TOKEN`, the
    Claude token, `HARNESS_ROLE`, and the basics (`PATH`, `HOME`, temp and locale), never
    `VIDHI_AGENT_KEY` or `VIDHI_AGENT_KEY_FILE`.
  - A Python check, `harness-secret-scan`, fails a PR whose added lines match private-key blocks
    or known token formats and prints file and line only; it runs in `test-guard.yml`. No new
    tool (gitleaks would be new tech); GitHub push protection is extra where the repository has
    it.
  - Every post the harness makes goes through one function that masks the same patterns.
  - Delivery: the guard part in port 2, environment and masking with `harness-step` in port 4,
    the scan with `test-guard.yml` in port 4.

### ADR 0001 section 4 (rule resolution)

- Stack rules load only for the languages and frameworks named in `[rules] stack`: a React
  project lists `typescript-react`, an Angular one would list `angular`. A project can add
  `.harness/rules/stack/<name>.md` for one the harness does not ship. Named `stack`, not
  `languages`, because most entries are frameworks (owner review of PR 3, 2026-12-07). Scoping a
  stack rule to folders (Python only under `backend/`) waits for a project that needs it; today
  every listed rule loads for every role.

### ADR 0001 section 5 (reusable workflows)

- `test-guard.yml` takes `pr`, `approvers` and `agent_slug` (port PR 4), uses no secret beyond
  `GITHUB_TOKEN`, and runs on PR opened and synchronize.

### ADR 0001 section 6 (identity and libraries)

- Everything the team posts, the reviewer included, shows as the App's bot login
  (`vidhi-agent[bot]` for the owner's App; any project can name its own, owner review of PR 6).
- `PyJWT[crypto]`: done in port PR 6. Its style section is under "Third-party libraries" in
  `docs/system/technical-design.md`.
- **New library: `httpx`.** The GitHub REST client (`harness-step`, `harness-ledger`, the test
  guard in CI) uses `httpx`, as in vaikhari-ai PR 62, so its tests carry over unchanged with
  httpx's mock transport. The owner approved it on 2026-12-07 (port PR 4). Vaikhari's backend uses
  `httpx2`; the two are separate packages and vidhi-ai does not depend on Vaikhari, so they need
  not match.

### ADR 0001 section 9 (port plan)

What each port added beyond ADR 0001's table:

| Port | Added |
|---|---|
| 2 core | `[rules] stack` (not `languages`), secret reads blocked |
| 4 runs | minimal environment, masking, `harness-secret-scan` |
| 7 team | the readable-code rule (vidhi-ai `CLAUDE.md` rule 9) as a core rule for every stack; the hook launcher |

## Consequences

- ADR 0001 reads as accepted on 2026-12-07; this record holds what changed after. Code and docs
  that cite one of the decisions above cite this record.
- A later change to packaging gets its own new record. Neither ADR 0001 nor this one is edited
  once accepted, except for a status line that names the record superseding it.
