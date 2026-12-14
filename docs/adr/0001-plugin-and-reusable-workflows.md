# 0001: Deliver the harness as a Claude Code plugin and reusable workflows, pinned by one tag

- **Status:** proposed (merging the PR that adds it accepts it)
- **Date:** 2026-12-07
- **Supersedes:** none. Vaikhari ADR 0006 is carried over as ADR 0002 and stays in force for how
  the team works; this record covers only how the harness is packaged and adopted.

## Context

The AI delivery harness (roles, commands, gates, guardrails, ledger, metrics) was built inside
Vaikhari (`rsoman/vaikhari-ai`, named `language-tutor-bot` until 2026-12-07) as harness v1: spec 014, ADR 0006, plan 014, and six
stacked PRs, #60 to #65, none merged. The owner is moving it to `rsoman/vidhi-ai` so that any
project can adopt it. Spec 001 says what adoption must do. This record says how.

Forces:

- Harness and product discussions were mixed in one repository. They need separate homes.
- The harness has three kinds of parts, each with its own distribution channel: Claude Code
  pieces (agents, skills, hooks), GitHub Actions pieces (workflows), and a Python CLI
  (`harness-step`, the guard, ledger, metrics).
- Each project must keep its own secrets, Claude GitHub App install, approvers and data.
- Nothing has run through the harness yet. Vaikhari is the only consumer, so abstractions for a
  second consumer are not justified.
- Stack is Python and TypeScript only. New tech is a hard gate.
- The owner works on Windows with LF line endings, 10 to 15 hours a week, on Claude Pro.

### Facts this design depends on

Checked on 2026-12-07 unless marked.

- A plugin can hold agents, skills, hooks, MCP servers and a `bin/` folder. It cannot ship a
  `CLAUDE.md`: "Claude Code doesn't load a `CLAUDE.md` at the plugin root". Instructions must be
  skills, and rules that must always hold should be hooks.
  ([plugin components](https://code.claude.com/docs/en/plugins/components))
- `${CLAUDE_PLUGIN_ROOT}` (install folder, changes per version), `${CLAUDE_PLUGIN_DATA}`
  (survives updates) and `${CLAUDE_PROJECT_DIR}` are substituted in skill, agent and hook content
  and exported to hook processes. (same page)
- Plugin agent frontmatter ignores `permissionMode`, `hooks` and `mcpServers`. Plugin hooks fire
  in every session where the plugin is enabled, not only when its skills run. (same page)
- Plugin skills are namespaced: `skills/spec/SKILL.md` in plugin `vidhi` runs as `/vidhi:spec`.
  (same page)
- A marketplace declared in project settings (`extraKnownMarketplaces`) with a `github` source can
  pin `ref` to a tag or a full commit SHA. SHA pins need Claude Code v2.1.324 or later. A
  relative plugin source (`"./"`) resolves inside the marketplace checkout, so the plugin comes
  from the pinned ref. A user can register only one marketplace per name.
  ([marketplace reference](https://code.claude.com/docs/en/plugins/marketplace-reference))
- Third-party marketplaces do not auto-update by default. If `plugin.json` sets `version`, users
  get a new copy only when it changes.
  ([publish](https://code.claude.com/docs/en/plugins/publish))
- `anthropics/claude-code-action@v1` accepts `claude_code_oauth_token` and has `plugins` and
  `plugin_marketplaces` inputs, and `claude_args` passes CLI flags. An OAuth token is tied to the
  subscription of the person who created it.
  ([GitHub Actions](https://code.claude.com/docs/en/github-actions))
- In a called workflow the `github` context is the caller's, so `actions/checkout` with no
  arguments checks out the caller's repository. A public caller can use only public reusable
  workflows. There is no documented context that gives the called workflow its own ref.
  ([reusable workflows reference](https://docs.github.com/actions/reference/reusable-workflows-reference))
- `secrets: inherit` is documented for callers "in the same organization or enterprise". Personal
  accounts are not mentioned in the English or German docs, and no other source found settles it.
  (unverified; this design passes secrets by name, so it does not depend on the answer;
  [reusing workflows](https://docs.github.com/en/actions/sharing-automations/reusing-workflows))
- An installation access token expires after 1 hour and is requested with
  `POST /app/installations/{id}/access_tokens`, authenticated by a JWT signed with the App's
  private key.
  ([installation tokens](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-an-installation-access-token-for-a-github-app))
- Content creation through the API and the web is capped at 80 requests a minute and 500 an hour,
  and GitHub may lower that without notice. GitHub App installation tokens get their own rate
  limit of at least 5,000 requests an hour.
  ([REST rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api))

## Options considered

1. **Copy the harness into each project (template repository or a sync script).** Simple to
   start. Every project then drifts from the others, and fixes have to be ported by hand. This is
   what the split is meant to end.
2. **Git submodule or subtree of vidhi-ai inside each project.** One source, pinned by commit.
   Submodules are awkward on Windows and in Actions, Claude Code would still need the project's
   own settings to point at agents and hooks, and the CLI would need its own install path.
3. **Claude Code plugin plus reusable workflows, pinned by one tag (the owner's choice).** Each
   part goes through the channel built for it: the plugin marketplace for Claude Code pieces,
   `workflow_call` for Actions, `uvx` for the CLI. The project holds only small caller files and
   settings. The costs are three channels to keep in step and the plugin limits listed above.

## Decision

Option 3, chosen by the owner on 2026-12-07. Details follow.

### 1. Repository layout

The repository root is the marketplace and also the plugin, so one checkout at one tag holds
everything.

```
vidhi-ai/
  .claude-plugin/
    marketplace.json        marketplace "vidhi", one plugin "vidhi" with source "./"
    plugin.json             name "vidhi", version X.Y.Z
  agents/                   product-owner, designer, engineer, lead-engineer, qa
  skills/<step>/SKILL.md    issue, spec, design, tests, review-tests, implement, review, qa,
                            triage, fix, bug, walkthrough, run
  hooks/hooks.json          PreToolUse guard, SessionStart rule injection
  rules/
    core/                   roles, writing, testing, review, delivery, adr-and-design
    stack/                  python.md, typescript-react.md (languages and frameworks)
  templates/                spec, plan, ADR, walkthrough, issue forms
  project-template/         the files a project copies when it adopts (see 5)
  src/vidhi/                the Python package (CLI entry points)
  tests/                    unit tests, features/*.feature, bdd/ step files
  pyproject.toml, uv.lock
  .github/workflows/
    review.yml, walkthrough.yml, test-guard.yml, step.yml, metrics.yml   reusable (workflow_call)
    ci.yml, release.yml                                                  vidhi-ai's own
  specs/, docs/adr/, docs/plans/, docs/walkthroughs/
```

CLI entry points keep their v1 names (`harness-step`, `harness-hook`, `harness-ledger`,
`harness-metrics`, `harness-walkthrough-check`, `harness-test-guard`) and add `harness-rules` and `harness-doctor`.
The package is renamed from `harness` to `vidhi` so that it cannot collide with a project folder
called `harness/`.

### 2. Plugin

- Agents and skills are the v1 files with two changes: commands are namespaced (`/vidhi:spec`), and
  every reference to a rule file goes through `harness-rules show <role>` (see 4) instead of a
  Vaikhari path.
- `harness-step` runs `claude -p "/vidhi:<step> <target>"` with `HARNESS_ROLE` set, as v1 does.
- The guard is a plugin `PreToolUse` hook in exec form, `command` plus `args`, so no shell is
  involved and it runs the same on Windows without Git Bash
  ([hooks, exec form and shell form](https://code.claude.com/docs/en/hooks)):

  ```json
  { "type": "command", "command": "uvx",
    "args": ["--from", "${CLAUDE_PLUGIN_ROOT}", "harness-hook"] }
  ```

  As in v1, it lets every call through when `HARNESS_ROLE` is unset, and exits 2 on any error when
  it is set. So every agent run, local or in Actions, must set `HARNESS_ROLE` (see 5).
- No unguarded team step (spec 001 AC29, AC30; owner review of PR 4, 2026-12-07). An unset role
  means a person's own session, so a team step must never run without one. A plugin
  `UserPromptExpansion` hook, matched on the `vidhi:` command names, blocks the expansion when
  `HARNESS_ROLE` is unset and tells the person to use `harness-step`. Each step skill also checks
  `HARNESS_ROLE` in its first command, so the refusal holds if the hook does not fire (whether it
  fires under `claude -p` is to be checked in port 7). `harness-step` sets `HARNESS_ROLE` from the
  step it runs and overwrites any value in the environment. Rejected: an explicit
  `HARNESS_ROLE=owner` with unset meaning read-only, because the owner's shell profile would pass
  `owner` to any step started from it, and every person would need the variable on every machine.
- A `SessionStart` hook prints the always-on rules (writing register, no em dashes, no emojis)
  as context, only when `HARNESS_ROLE` is set (spec 001 AC9).
- Measured on 2026-12-07 (uv 0.11.32, Linux, a one-file test package): the first
  `uvx --from <local folder>` call builds the package (0.9 s), and later calls take 0.05 to 0.07 s.
  uvx caches the build by path, so it does not rebuild per call. Each plugin version installs to
  its own folder, so a new version gets a fresh build. `uv run --project` was slower (0.5 s, then
  0.1 s) and writes `uv.lock` and `.venv` into the plugin folder, which the docs say not to do, so
  it is not used.
- Catch for the maintainer: the same cache ignores edits to a folder it has already built. When
  developing vidhi-ai with `--plugin-dir` on a working copy, run `uvx --reinstall` after changing
  the CLI.
- Measured on Windows by the owner (2026-12-07): 4.34 s for the first `uvx` call, 0.67 s cached,
  on every tool call. So the fallback is adopted (owner, 2026-12-14; built in port PR 7): the
  `SessionStart` hook, still started through `uvx`, installs the package once into
  `${CLAUDE_PLUGIN_DATA}/venv-X.Y.Z`, and the guard and `UserPromptExpansion` hooks call
  `venv-X.Y.Z/Scripts/harness-hook.exe` directly, with `onFailure: block`. On Linux and macOS
  that path is a link to `bin/harness-hook`, so one exec-form path works on every OS. Details in
  `docs/system/technical-design.md`. The guard example above shows the first design; the shipped
  `hooks/hooks.json` is the source of truth.

### 3. Project settings: `.harness/project.toml`

The v1 file (PR #60) stays, with three additions. Everything is TOML, read with `tomllib`.

```toml
[project]
id = "vaikhari"
repository = "rsoman/vaikhari-ai"
vidhi_version = "0.1.0"              # new: must match the plugin ref and workflow refs (doctor)
owner_variable = "HARNESS_OWNER"     # as in v1; the variable's value is now a comma-separated list
model = "sonnet"

[paths]
forbidden = ["docs/conventions/", "docs/adr/", ".githooks/"]  # added to the floor
owner_only = ["backend/src/tutor/llm/", "..."]
tests = ["backend/tests/", "frontend/e2e/", "frontend/src/*.test.ts"]
secrets = []                         # new: more secret files, added to the harness's own list

[rules]                              # new
stack = ["python", "typescript-react"]  # languages and frameworks; only these rules load

[roles.engineer]
write = ["backend/", "frontend/", "docs/plans/", "docs/system/"]
# product-owner, designer, lead-engineer, qa as in v1

[caps]                               # turn caps per step, as in v1
[[runners]]                          # how to run one test file, as in v1
```

- **Floor.** The harness always forbids `.harness/`, `.claude/`, `.github/`, `CLAUDE.md` and
  `.env*`, whatever `forbidden` says. A project can only add to it (spec 001 AC12). Without the
  floor, a project that left `.claude/` out would let a role switch the guard off. Confirmed by
  the owner on 2026-12-07.
- **Secrets** (spec 001 AC25 to AC28, owner review of PR 3, 2026-12-07). Reading is guarded too,
  not only writing. The harness's own secret list is `.env`, `.env.*`, `*.env`, `.envrc`, `*.pem`,
  `*.key`, SSH key names, `.git-credentials`, `.netrc`, `.ssh/`, and the GitHub CLI's config folder
  (`~/.config/gh/`, on Windows `%APPDATA%\GitHub CLI\`), matched without regard to case; env
  templates (`.env.example`) stay readable. `[paths] secrets` adds to the list and cannot remove
  from it. For a role, the guard blocks the Read and Grep tools and any shell command that names a
  secret path, read-only commands and inline code included. Glob only lists names, so it is not
  checked. A broad search over a folder can still open a secret inside it; the next three layers
  are the backstop. `harness-step` starts Claude with a minimal environment: the App
  token as `GH_TOKEN`, the Claude token, `HARNESS_ROLE`, and the basics (`PATH`, `HOME`, temp and
  locale), never `VIDHI_AGENT_KEY` or `VIDHI_AGENT_KEY_FILE`. A Python check,
  `harness-secret-scan`, fails a PR whose added lines match private-key blocks or known token
  formats and prints file and line only; it runs in `test-guard.yml`. No new tool (gitleaks would
  be new tech); GitHub push protection is extra where the repository has it. Every post the
  harness makes goes through one function that masks the same patterns. Delivery: the guard part
  in port 2, environment and masking with `harness-step` in port 4, the scan with `test-guard.yml`
  in port 4.
- **Labels** (`ai:needs-human`, `ai:stuck`, `owner:human`, `feature`, `bug`, `ready`) stay fixed
  by the harness. Making them configurable waits for a project that needs it.
- **Approvers.** The owner's login stays in a repository variable, not in the file (owner, Q9).
  The value is read as a comma-separated list, so a second approver needs no harness change. All
  approvers can pass all gates. Per-gate approvers wait for a real need. Merging stays with
  GitHub branch protection.
- **More contributors (Q9).** Each contributor's own sessions get the plugin from the project's
  committed settings and use their own Claude subscription. Actions runs use whichever token the
  project stores. Because an OAuth token is tied to one person's subscription, a project with
  several active contributors should move Actions to an API key, which needs its own ADR in that
  project (Vaikhari rule 8).

### 4. Rule resolution

Claude Code has no layering for plugin rules, so the CLI resolves them.

- Generic rules live in `rules/` in the plugin. Project rules live in `.harness/rules/` in the
  project, with the same relative names.
- For each rule name: if the project has `<name>.md`, it replaces the generic one. If it has
  `<name>.extra.md`, that is appended after the generic one. If it has both, `harness-rules` and
  `harness-doctor` fail and name the rule (spec 001 AC7). No section-level merging.
- Stack rules load only for the languages and frameworks named in `[rules] stack`: a React project
  lists `typescript-react`, an Angular one would list `angular`. A project can add
  `.harness/rules/stack/<name>.md` for one the harness does not ship. Named `stack`, not
  `languages`, because most entries are frameworks (owner review of PR 3, 2026-12-07). Scoping a
  stack rule to folders (Python only under `backend/`) waits for a project that needs it; today
  every listed rule loads for every role.
- `harness-rules show <role>` prints the resolved set, each rule headed by its source and version.
  Skills and agents run it to load their rules. The owner runs it to check (AC8).
- The project's own `CLAUDE.md` still loads natively and holds product rules. Where it conflicts
  with a harness rule, the project wins, and the reviewer flags the conflict as non-blocking.
- The run record's harness hash becomes `vidhi_version` plus a hash of the resolved rule files
  (AC10).

### 5. Workflow interfaces

Each reusable workflow is `on: workflow_call` with explicit inputs and secrets. Consumers pass
secrets by name, not with `secrets: inherit`: that keyword is not documented for personal
accounts, and explicit secrets show what each workflow can reach. Triggers stay in the caller,
because reusable workflows cannot own them, and `permissions` are set in the caller, because a
called workflow can only keep or reduce them.

| Workflow | Inputs | Secrets | Caller trigger in v1 |
|---|---|---|---|
| `review.yml` | `pr`, `max_turns`, `agent_app_id` | `CLAUDE_CODE_OAUTH_TOKEN`, `VIDHI_AGENT_KEY` | PR opened, ready, `re-review` label |
| `walkthrough.yml` | `pr`, `approvers` | none (`GITHUB_TOKEN`) | PR events, issue comments |
| `test-guard.yml` | `pr`, `approvers`, `agent_slug` (port PR 4) | none (`GITHUB_TOKEN`) | PR opened, synchronize |
| `step.yml` (v1.1) | `step`, `target`, `approvers`, `agent_app_id` | `CLAUDE_CODE_OAUTH_TOKEN`, `VIDHI_AGENT_KEY` | issue labelled `ready`, gate comments |
| `metrics.yml` | `since` | none | weekly schedule |

Inside each one: check out the caller (default), then check out `rsoman/vidhi-ai` at the
workflow's own version into `${{ runner.temp }}/vidhi`, outside the caller's workspace. The guard
already refuses every write outside the repository, so agents cannot change the harness they run
under; a checkout inside the workspace would have needed its own floor entry. The version is a
literal that the release script stamps into every workflow file, because no context gives it. A
test in vidhi-ai's CI fails if any stamped version differs from `plugin.json` and `pyproject.toml`.

Every job that runs Claude goes through `harness-step` and never calls Claude directly:

- `harness-step` sets `HARNESS_ROLE`, the turn cap and the model, and writes the run record
  (spec 001 AC10), in Actions exactly as on the owner's machine. It runs
  `claude -p ... --plugin-dir <vidhi checkout>`, with the Claude Code CLI installed from npm in the
  job (Node is already in the stack).
- The job sets `HARNESS_ROLE` in its environment and its first step fails if it is empty, before
  Claude starts (carried over from Vaikhari plan 014 C56).
- `review.yml` runs the independent reviewer as role `reviewer` (writes nothing), through
  `harness-step review`. The v1 `review.yml` called `claude-code-action` directly; that ends.
- The project's committed settings also enable `vidhi@vidhi` from the marketplace. A fresh runner
  has not installed it, so I expect only the `--plugin-dir` copy to load. (inferred from the
  install docs; the first Actions run checks that the guard fires once per call, not twice)

`project-template/` holds the caller files a project copies: `.claude/settings.json`,
`.harness/project.toml`, `.github/workflows/vidhi-*.yml` and the issue forms.

### 6. Agent identity (Q5)

Agent runs post as a GitHub App, never as the owner.

- The owner creates one private GitHub App, `vidhi-agent`, with Contents, Issues and Pull requests
  read and write (Metadata read is added by GitHub), no Workflows permission, and no webhook. It is
  installed on each project. Without the Workflows permission the App cannot push changes to
  `.github/workflows/`, which backs up the guard's floor in GitHub itself. Each project stores the App's private key as
  the secret `VIDHI_AGENT_KEY` and its App ID as the variable `VIDHI_AGENT_APP_ID`, which callers
  pass as the `agent_app_id` input (spec 001 AC16). The owner's machine keeps the key outside any
  repository, and `.harness/project.toml` does not name its path: the CLI reads it from the
  environment variable `VIDHI_AGENT_KEY_FILE`.
- `harness-step` signs a JWT with the key, looks up the project's installation with
  `GET /repos/{owner}/{repo}/installation`, mints a one-hour installation token, and passes it to
  the agent as `GH_TOKEN`. In Actions the job mints the token with
  `actions/create-github-app-token` (App ID plus key) and hands it to `harness-step`. Everything
  the team posts, the reviewer included, shows as the App's bot login (`vidhi-agent[bot]` for the
  owner's App; any project can name its own, owner review of PR 6).
- Consequence for owner decision 3: a project needs the `vidhi-agent` install, not the Claude
  GitHub App, because no workflow uses `claude-code-action` any more. The Claude App becomes
  optional (owner, 2026-12-07). Claude itself is unchanged: `harness-step` runs Claude Code on the
  owner's subscription token; the App is only the GitHub identity that posts and pushes. Pushes
  made with an App token do start other workflows, unlike `GITHUB_TOKEN`.
- A gate counts only if a listed approver posted it. The footer check from v1 stays as a second
  line of defence.
- No agent approves or merges. The guard blocks `gh pr merge` and `gh pr review --approve` (and
  the matching `gh api` calls, as best effort) in every role, from port PR 2. Each project also
  sets a ruleset on its default branch: changes only through a PR, 1 approving review, required
  checks green, and only the owner on the bypass list. Whether GitHub counts an App's approval
  toward required reviews is not verified; with the guard and the ruleset it does not matter.
- Why not a machine account: the owner's account was blocked after several PRs were opened at
  once. I infer GitHub's anti-abuse checks on a new account, on top of the documented content
  limits; GitHub gives no reason. Apps are GitHub's intended identity for automation. Their
  rate limits are separate and higher, and they need no second email or seat. The harness also
  runs one feature at a time (Vaikhari spec 014 AC30) and backs off on HTTP 403 or 429 with `Retry-After`.
- Remaining gap: an agent on the owner's machine could still run `gh auth token` and use the
  owner's login. The guard blocks `gh auth` and access to the keyring files, as best effort, and
  the reviewer flags any comment from the owner's login during an agent run.
- New library: minting the token locally needs an RS256 JWT, which the Python standard library
  cannot sign, so the CLI uses `PyJWT[crypto]`. The owner approved it on 2026-12-07. Port PR 6
  adds its style section (pinned in `uv.lock`, imported only in the token module), as the
  new-tech rule requires. Done in port PR 6: the style section is under "Third-party libraries" in
  `docs/system/technical-design.md`.
- New library: the GitHub REST client (`harness-step`, `harness-ledger`, the test guard in CI)
  uses `httpx`, as in vaikhari-ai PR 62, so its tests carry over unchanged with httpx's mock
  transport. The owner approved it on 2026-12-07 (port PR 4). Vaikhari's backend uses `httpx2`;
  the two are separate packages and vidhi-ai does not depend on Vaikhari, so they need not match.
- Naming: `VIDHI_AGENT_KEY` is always the key's contents (a GitHub secret); `VIDHI_AGENT_KEY_FILE`
  is always a path on the owner's machine. The CLI never guesses which one it was given.

### 7. Versioning and release

- One semver tag `vX.Y.Z` covers the plugin, the workflows and the CLI (owner, Q6). There is no
  floating `v1` tag, so a consumer only moves when it changes its pin. Versions stay `0.x` until
  the MVP. In `0.x`, a minor bump means a breaking change.
- Breaking means a project must act: a settings key changed, a command renamed, a workflow input
  or secret changed, or a rule file renamed.
- Release: one PR bumps `plugin.json`, `pyproject.toml`, the stamped workflow versions and
  `CHANGELOG.md` (what changed and the upgrade steps). After the owner merges it, `release.yml`
  tags the merge commit and creates a GitHub release with the changelog section.
- Consumer pin, in three places checked by `harness-doctor` in the project's CI (AC3):
  `.claude/settings.json` marketplace `ref: "vX.Y.Z"`, every `uses: rsoman/vidhi-ai/...@vX.Y.Z`,
  and `vidhi_version` in `.harness/project.toml`.
- One version per computer (Q8): the marketplace name `vidhi` can be registered only once. When a
  second project needs a different version, that project's settings name a second marketplace
  such as `vidhi-next` at the other ref.

### 8. Vaikhari adoption

One PR in Vaikhari, after v0.1.0 is released:

- adds `.claude/settings.json` with the `vidhi` marketplace pinned to `v0.1.0` and
  `enabledPlugins: {"vidhi@vidhi": true}`;
- updates `.harness/project.toml` to the new schema;
- adds `.harness/rules/` with the Vaikhari-specific parts of `python.md`, `react.md` and
  `testing.md` as `.extra.md` files, and keeps `architecture.md`, `security.md` and
  `code-style.md` where they are (owner, Q11);
- replaces `review.yml` with a caller of the reusable one, and adds callers for walkthrough and
  test guard;
- adds Vaikhari ADR 0007, "Vaikhari uses vidhi-ai v0.1.0", which supersedes ADR 0006, and updates
  `CLAUDE.md`'s rulebook table and rule 2 to point at the harness;
- removes the `review` skill in `.claude/skills/`, which the plugin's `/vidhi:review` replaces.

### 9. Migration of Vaikhari PRs 60 to 65

PRs 60 to 65 stay open and unmerged, and nothing is pushed to them. Each port is a new vidhi-ai PR
that carries the original's tests, uses the new package name and paths, and links the original.
The PR body lists what changed from the original, so the owner reviews the delta and not 7,700
lines from scratch.

| Order | vidhi-ai PR | Carries | New in the port |
|---|---|---|---|
| 0 | this PR | | spec 001, ADR 0001, templates |
| 1 | docs port | spec 014, ADR 0006, plan 014 as spec 002, ADR 0002, plan 002; walkthroughs | numbering restarted, Vaikhari paths generalised |
| 2 | core | #60 guard, test guard, project settings | package `vidhi`, floor, `[rules] stack`, `harness-rules`, secret reads blocked, `uvx` latency check on Windows |
| 3 | loop | #61 ledger, evidence check, loop stops | none |
| 4 | runs | #62 run records, `harness-step`, test guard in CI | `test-guard.yml` reusable, namespaced commands, rules hash in the record, minimal environment, masking, `harness-secret-scan` |
| 5 | metrics | #63 weekly metrics | `metrics.yml` reusable |
| 6 | gates | #64 gates, red check, walkthrough check | approver list, App token, `walkthrough.yml` reusable |
| 7 | team | #65 agents, commands, issue forms | plugin manifest, `rules/` split from Vaikhari conventions (with the readable-code rule, vidhi-ai `CLAUDE.md` rule 9, as a core rule for every stack), `project-template/`, `harness-doctor` |
| 8 | release | | `CHANGELOG.md`, `release.yml`, tag `v0.1.0` |

Then the Vaikhari adoption PR (section 8). After the owner reviews each port, its original is
closed with a comment linking the successor, only on the owner's say-so (spec 001 AC20).

Ports 2 and 4 are near 1,800 lines each, mostly tests. They go over the 400-line guideline. The
owner accepted that on 2026-12-07 for ports whose logic is unchanged; a port is split only where it
adds new logic.

Timeline to 13 Dec (owner, Q14): Mon PR 0 and 1, Tue 2 and 3, Wed 4 and 5, Thu 6, Fri 7 and 8,
Sat Vaikhari adoption and the first feature run. The owner's review time is the bottleneck, not
the coding.

## Consequences

- Easier: one source for every project; harness changes are reviewed, versioned and released on
  their own; a project upgrades in one PR; product threads stop carrying harness work.
- Harder: three channels in step, so `harness-doctor` and the stamped-version test are required,
  not optional. Plugin rules need the CLI to resolve them, which is one more moving part than
  `CLAUDE.md` imports. Skills become `/vidhi:<step>`, so muscle memory and docs change.
- One version per computer until a second marketplace name is needed.
- The GitHub App adds one setup step per project (install, store the key and App ID), and possibly one library (section 6).
- Every Actions run downloads the vidhi-ai checkout and resolves the CLI, adding a few seconds.
  (inferred, measure in the first run)
- Revisit when: a second project adopts the harness (configurable labels, per-gate approvers,
  section-level rule merges); a project moves Actions to an API key; Claude Code adds rule or
  memory files to plugins; or `uvx` latency forces the venv fallback.
