# 0007: The weekly metrics run writes its branch with a deploy key

- **Status:** proposed (merging the PR that adds it accepts it)
- **Date:** 2026-12-16
- **Supersedes:** ADR 0001 section 5, for `metrics.yml` only: its inputs, its secrets ("none") and
  its caller trigger. The rest of ADR 0001 stays in force, including passing secrets by name.

## Context

Spec 010 keeps each project's metrics files on a branch used only for them (AC4), which no team
member can change (AC5). The team's agent App can write any unprotected branch, so the branch needs
a ruleset whose only automated writer is the metrics run. ADR 0001 section 5 gave `metrics.yml` no
secrets, assuming the workflow's own `GITHUB_TOKEN` would do.

Tested on 2026-12-16 in temporary public repositories on a personal account:

- A ruleset that names the GitHub Actions app as a bypass actor is refused: "Actor GitHub Actions
  integration must be part of the ruleset source or owner organization".
- A deploy key on the bypass list creates and writes the branch. `GITHUB_TOKEN` with
  `contents: write` can neither force-push nor delete it.
- An environment limited to the default branch refuses a run from another branch.
- A reusable workflow in another repository that declares a secret and names the environment
  receives the environment's value when the caller passes the secret by name, and an empty value
  when the caller passes nothing.

## Options considered

1. A deploy key on the bypass list, held in a branch-limited environment: meets AC4 and AC5, at the
   cost of one secret that the owner adds to each project.
2. The same, passed with `secrets: inherit`: also works, but hands every secret of the project to
   the workflow. Not needed, since passing by name works.
3. A second GitHub App on the bypass list: its tokens are short-lived, but every project would
   create, install and keep the key of another App.
4. A weekly pull request to the default branch: no new secret, but the owner reviews and merges
   one every week.
5. Files kept only with the workflow run: no new secret, but GitHub deletes them after 90 days at
   most on a public repository, so there is no long history.
6. A database: needs hosting, a schema and a secret, and spec 002 leaves it to a later milestone.

## Decision

`metrics.yml` writes the `vidhi-metrics` branch with a deploy key that has write access, held as the
secret `VIDHI_METRICS_KEY` in the environment `vidhi-metrics`, which only the default branch may
use. The caller passes it by name.

| Workflow | Inputs | Secrets | Caller trigger |
|---|---|---|---|
| `metrics.yml` | `since`, `approvers`, `agent_slug` | `VIDHI_METRICS_KEY` | weekly schedule, and by hand |

The branch's ruleset restricts creating, updating, deleting and force-pushing it. Its bypass list
holds deploy keys and the repository admin role, nothing else. The run reads GitHub with
`GITHUB_TOKEN`; the key is only for git.

## Consequences

- Each project's owner creates the key, the environment and the ruleset once. The setup guide says
  how, `harness-doctor --github` checks what GitHub lets it read, and no command creates, reads or
  prints the key.
- The key does not expire. It can write any branch that no rule protects, so the environment's
  branch limit and the default branch's ruleset matter. Replacing it means adding a new deploy key
  and secret and deleting the old ones.
- A deploy key bypass covers every deploy key with write access on the repository. Only an admin can
  add one.
- A private repository may need a paid GitHub plan for the ruleset and the environment limit
  (rulesets: yes; environments: not verified).
- Revisit if GitHub lets a personal repository name the Actions app as a bypass actor, or if the
  projects move to an organization: the key could then go.
