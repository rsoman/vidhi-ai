# Plan 010: Weekly metrics run on GitHub, technical design

Technical plan for `specs/010-weekly-metrics-on-github.md` (issue #21). The spec says what and why;
this plan says how. Tests are tagged `spec010_ACn`. No new dependency.

**Status:** approved by the owner (2026-12-16) and built, in PRs #68 and the workflow PR.

## Decisions (owner, 2026-12-16)

- D1: spec 010 is approved.
- D2: only full runs are published; a `since` run keeps its files with the run.
- D3: the run writes the branch with a deploy key.

## What the branch test showed (AC5)

Tested in a temporary public repository on a personal account, 2026-12-16.

| Test | Result |
|---|---|
| Ruleset with the Actions app (`Integration` 15368) as bypass actor | Refused: "must be part of the ruleset source or owner organization" |
| Deploy key on the bypass list creates and writes the branch | Accepted |
| `GITHUB_TOKEN` with `contents: write` force-pushes or deletes | Refused |
| Reusable workflow reads the environment secret, caller without `secrets: inherit` | Empty |
| The same with `secrets: inherit` | The key is read and pushes |
| Run from a branch other than the default uses the environment | Blocked by GitHub |

With the reusable workflow in **another** repository than the caller, tested the same day with a
dummy value:

| The caller | The workflow, which declares the secret and names the environment, receives |
|---|---|
| passes `VIDHI_METRICS_KEY` by name | the environment's value |
| uses `secrets: inherit` | the environment's value |
| passes nothing | empty |

So the key is passed by name, as ADR 0001 section 5 asks. ADR 0007 records the key, superseding
that section's "no secrets" for `metrics.yml`.

A `DeployKey` bypass covers every deploy key with write access, and only an admin can add one.

## Contract

### Caller, `project-template/.github/workflows/vidhi-metrics.yml`

- `schedule`: Mondays 05:17 UTC (off the hour, where GitHub delays fewer runs).
- `workflow_dispatch` with optional input `since`.
- `permissions`: `contents: read`, `pull-requests: read`, `issues: read`, `checks: read`.
- `uses: rsoman/vidhi-ai/.github/workflows/metrics.yml@vX.Y.Z` with `since`,
  `approvers: ${{ vars.HARNESS_OWNER }}`, `agent_slug: ${{ vars.VIDHI_AGENT_SLUG }}`, and
  `secrets:` with `VIDHI_METRICS_KEY: ${{ secrets.VIDHI_METRICS_KEY }}`. The line looks empty to
  the caller, which has no environment, but it is what lets the environment's value through.

New: the environment `vidhi-metrics`, limited to the default branch, holding the secret
`VIDHI_METRICS_KEY` (the private half of a deploy key with write access).

### Reusable `.github/workflows/metrics.yml`

Declares the secret `VIDHI_METRICS_KEY` under `on.workflow_call`, not required. One job with
`environment: vidhi-metrics`, `concurrency: vidhi-metrics-${{ github.repository }}`,
`cancel-in-progress: false`, `timeout-minutes: 30`.

1. Check out the project's **default branch** (never the ref the run was started from) with
   `ssh-key: ${{ secrets.VIDHI_METRICS_KEY }}`. Fail with a message naming the secret when it is
   empty, because an empty `ssh-key` silently falls back to `GITHUB_TOKEN`.
2. Check out vidhi at this workflow's version and move it to `$RUNNER_TEMP/vidhi`, as `review.yml`
   does. Set up `uv`.
3. `harness-doctor` (a version disagreement fails here, AC11).
4. `harness-metrics --export [--since D] [--publish vidhi-metrics] --summary "$GITHUB_STEP_SUMMARY"`
   with `GITHUB_TOKEN`, `HARNESS_OWNER`, `VIDHI_AGENT_SLUG` in `env`. `--publish` only when `since`
   is empty (D2).
5. When `since` is set, upload the two files as an artifact.

Inputs reach the shell only through `env`, never inside `run:`.

### CLI: `harness-metrics`

| Option | Meaning |
|---|---|
| none | As today: writes `.harness/metrics/prs.csv` |
| `--since YYYY-MM-DD` | Only PRs created on or after the date. A bad date exits 2 |
| `--export` | Also writes `export.jsonl`, from the same reads |
| `--publish BRANCH` | Writes both files, commits them to the branch and pushes; refused with `--since`, for the default branch and for a branch holding other files |
| `--summary FILE` | Appends a short markdown summary, also when reading or publishing fails |

Exit codes stay: 0 ok, 1 failed, 2 setup missing. `harness-export` is unchanged.

### The `vidhi-metrics` branch

An orphan branch holding only `prs.csv` and `export.jsonl` at its root. One commit per changed
run, authored by `github-actions[bot]`, message `Metrics YYYY-MM-DD: N PRs`. Never force-pushed.

After review of the workflow PR, the reusable workflow has two jobs instead of the one above:
`collect` (no secret) and `publish` (environment and key, standard library only), so third-party
packages never run beside the key.

## Changes

### Read once, within the API quota

The workflow's `GITHUB_TOKEN` is limited to 1,000 REST requests an hour per repository.
`GitHubMetricsSource` makes at least 5 to 6 per PR, and running metrics and then export reads
everything twice. At 56 PRs (vaikhari-ai today) twice is roughly 700, so it would start failing
near 80 PRs.

- A small wrapper in `services/` caches `metric_prs()`, so both files come from one read. This
  also means they describe the same moment.
- `--since` filters the listed PRs **before** the per-PR reads.
- Reading once still tops out somewhere near 160 PRs for a full run. Out of scope here; open a
  follow-up issue to re-read only PRs whose `updated_at` changed. Until then the run fails clearly
  and keeps the old files (AC8).

### Files

| File | Change |
|---|---|
| `src/vidhi/cli/metrics.py` | The options above. `command_setup` passes `since` to the source |
| `src/vidhi/adapters/metrics_source.py` | `since` in the constructor |
| `src/vidhi/services/metrics.py` | Say "No pull requests found" for zero rows (header-only CSV) |
| `src/vidhi/services/metrics_weekly.py` (new) | Run metrics then export over one cached read; publish only if both succeed; build the summary |
| `src/vidhi/adapters/git_branch.py` (new) | Commit two files onto a branch without touching the working tree (`hash-object`, `mktree`, `commit-tree`, `push`); create the branch when missing; no commit when the tree is unchanged (AC6) |
| `.github/workflows/metrics.yml` (new) | As above |
| `project-template/.github/workflows/vidhi-metrics.yml` (new) | The caller |
| `src/vidhi/services/github_settings.py` | Offer a second ruleset, `vidhi: metrics branch`, and the environment; `harness-doctor --github` checks both and names the secret. The setup command never creates or reads the key. The default-branch reading is unchanged |
| `src/vidhi/cli/setup.py` | Wording where it lists the changes, if it counts them |
| `tests/test_release.py`, `tests/test_team_files.py` | Add the two new workflow files to the expected lists |
| `tests/test_setup_command.py`, `tests/test_doctor_github.py` | The fourth setting and the new check |
| `docs/setup-guide.md` | The caller, creating the deploy key and secret, the second ruleset by hand, running by hand, reading earlier weeks |
| `docs/system/architecture.md`, `technical-design.md` | `metrics` moves from planned to built; the branch in the trust boundaries |
| `docs/product/metrics.md` | MET-9 to MET-15 to built; MET-2 to MET-4 and MET-7 checked against what ships |
| `CHANGELOG.md` | What changed, and what a project does to upgrade: add the caller, the key, the environment and the ruleset (AC12) |

`release.py` needs no change: its stamp globs already cover both new workflow files.

## Order of work

1. Spec PR #67 merged.
2. PR A (CLI): C1 to C7.
3. ADR 0007, approved by the owner.
4. PR B (GitHub): C8 to C10, shown failing; then the workflow, caller, ruleset, environment,
   doctor, setup guide, changelog and system docs.
5. After the release, and once vaikhari-ai is on the harness: run by hand, confirm the branch and
   summary, run again (no commit), and confirm a push to the branch with the agent App is refused.

## Checks

- C1 (AC2, AC9): `--since` excludes older PRs and makes no per-PR request for them; a period with
  no PRs gives a header-only CSV, an empty export and "No pull requests found".
- C2 (AC3): `--export` reads each PR once and writes both files for this project only.
- C3 (AC4): the first publish to a local bare repository creates an orphan branch with exactly the
  two files; the next changed run adds one commit on top; the working tree is untouched.
- C4 (AC6): an unchanged run adds no commit.
- C5 (AC7): the summary names the PR count and the kinds seen on 3 or more PRs.
- C6 (AC8): a missing token, 401, rate limit or both owner labels publishes nothing, leaves the
  branch as it was and puts the reason in the summary.
- C7 (AC8): a push rejected because the branch moved fails the run; it is never forced.
- C8 (AC1, AC10, AC11): the caller holds only triggers, permissions, `uses` and the one secret passed by name;
  the workflow reads no secret but `VIDHI_METRICS_KEY`; vidhi is checked out at the stamped version;
  no Claude step.
- C9 (AC5): the wanted ruleset has the four rules and only the admin role and `DeployKey` as bypass
  actors; the doctor reports a missing or wider ruleset, or an environment open to other branches.
  Enforcement by GitHub itself is the test above and step 5, not a scenario.
- C10 (AC12): the setup guide names the caller and the ruleset; the changelog says how to upgrade.

## Risks

- GitHub turns off scheduled workflows in a public repository after 60 days without activity. Say
  so in the setup guide.
- A public repository's metrics branch is public. It holds what the PR comments already show, plus
  the recorded command and prompt of each run, also already in those comments.
- A project's deploy integration may build every branch. If so, exclude `vidhi-metrics` there.

## Non-behavioural criteria

- [ ] Lint, format, types, import layers, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.
