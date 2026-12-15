# 0004: The setup command reads and changes GitHub through the owner's gh

- **Status:** proposed (merging the PR that adds it accepts it)
- **Date:** 2026-12-15
- **Supersedes:** none

## Context

Spec 003 lets `harness-init` apply a project's GitHub settings after asking (AC14 to AC18), and
lets `harness-doctor --github` check them (AC19, AC20). Three questions follow that ADR 0001 and
ADR 0003 do not answer:

1. Which sign-in the command uses. AC17 forbids it to set, read, print or store a key or token.
2. How the default branch is protected: classic branch protection or a repository ruleset.
3. How the doctor tells that the agent App is installed on the repository. GitHub answers that
   question only to the App itself (`GET /repos/{r}/installation` needs the App's JWT); an owner's
   OAuth sign-in cannot ask it.

## Options considered

Sign-in:

1. The command reads `GITHUB_TOKEN` and calls the API with httpx, as `harness-step` does. Simple,
   but the command then holds a token, which AC17 forbids.
2. The command runs the owner's `gh api` as a subprocess. `gh` keeps its own sign-in in the
   system keyring; the command never sees it. Needs `gh`, which the guide already lists for the
   owner. Chosen.

Protection:

1. Classic branch protection (`PUT /branches/{b}/protection`). One per branch, and it replaces
   whatever the owner set there.
2. A repository ruleset named `vidhi: default branch`, targeting `~DEFAULT_BRANCH`: a PR with one
   approval, the harness checks required, and only the repository admin role on the bypass list
   (actor type `RepositoryRole`, id 5). Rulesets add up, so the owner's own rulesets stay as they
   are. This is the shape the owner already uses on `rsoman/vidhi-ai`. Chosen. The command changes
   only its own ruleset. The doctor reads every active ruleset for the default branch, and counts
   only rulesets whose bypass list holds nothing but the admin role. It does not read classic
   protection, and says so when no ruleset is found.

Agent App check:

1. Skip it. Leaves AC19 short.
2. Sign a JWT with the App key the owner already keeps on their computer for local team runs
   (`VIDHI_AGENT_KEY_FILE`, `VIDHI_AGENT_APP_ID`; `vidhi.apptoken`) and ask for the installation.
   Chosen. The key is read in `vidhi.apptoken` only, as today. Without it the check is reported as
   not run (AC20), never as passed.

## Decision

`harness-init` and `harness-doctor --github` use the owner's `gh` for every GitHub read and write,
and never handle a token. The default branch is protected by the harness's own ruleset. The agent
App check signs in as the App with the owner's local key, only in the doctor.

## Consequences

- The owner needs `gh` signed in with admin rights on the project to apply settings. Without it the
  command names each refused change and the owner follows the guide by hand.
- Rulesets on private repositories need a paid GitHub plan, and so does classic protection. The
  guide says so.
- If GitHub changes the admin role id or the check-run name format, the ruleset and the doctor
  change with it. Vaikhari's setup is the first check of the name `test-guard / test-guard`.
- A team run never runs the command: it refuses when `HARNESS_ROLE` is set, because its `gh` calls
  would bypass the guard's path checks.
