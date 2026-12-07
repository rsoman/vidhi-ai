# Harness v1: how Vaikhari names map under ADR 0001

Spec 002, plan 002 and ADR 0002 were written inside Vaikhari and are carried over unchanged in
substance. They name Vaikhari's paths and tools. This page says how to read those names now that
the harness lives here (ADR 0001). Where the two disagree, ADR 0001 wins.

| In spec 002, plan 002, ADR 0002 | Under ADR 0001 |
|---|---|
| `harness/` (Python package `harness`), `uv run --project harness <cmd>` | `src/vidhi/` in this repository (package `vidhi`); run with `uvx --from` the plugin folder locally, or from the pinned checkout in Actions. Command names stay `harness-*` |
| `.claude/agents/`, `.claude/skills/<step>/`, `/<step>` | Plugin `agents/` and `skills/<step>/` in this repository; commands are `/vidhi:<step>` |
| `.claude/hooks/guard.sh` and the hook in `.claude/settings.json` | Plugin `hooks/hooks.json`, exec form, no bash |
| `.claude/settings.json` in the project | Only the marketplace pin and `enabledPlugins` |
| `.harness/project.toml` | Unchanged location; schema per ADR 0001 section 3 (adds `vidhi_version`, `[rules]`, the floor) |
| `docs/conventions/*.md` rule files loaded by role | Generic rules in `rules/` here, resolved with the project's `.harness/rules/` by `harness-rules show <role>` (ADR 0001 section 4) |
| `.github/workflows/review.yml`, `walkthrough.yml`, `ai-pipeline.yml` | Reusable workflows here (`review.yml`, `walkthrough.yml`, `test-guard.yml`, `step.yml`, `metrics.yml`), called from thin project callers |
| `anthropics/claude-code-action` in workflows | Not used; every Claude job runs `harness-step` (ADR 0001 section 5) |
| Comments posted with the owner's token, told apart by the Claude Code footer | Agents post as the agent GitHub App installed on the project (`vidhi-agent` for the owner's projects; ADR 0001 section 6); gates count only from listed approvers (ADR 0001 section 6) |
| `HARNESS_OWNER` holds one login | Same variable, read as a comma-separated list of approvers |
| `metrics/`, ledger, run records | Unchanged: they stay in each project |
| `backend/`, `frontend/`, `docs/product/`, `docs/system/`, `docs/design/`, owner-only tutor areas | Vaikhari's own areas, now set in Vaikhari's `.harness/project.toml`; examples only for other projects |
| PR numbers such as #59 to #65, #12 | vaikhari-ai PRs, unless a document says otherwise |
| Milestones M0, M1, M2 | Vaikhari's milestones; the harness MVP is v0.1.0 by 13 Dec 2026 |

Walkthroughs: no walkthrough files are committed in vaikhari-ai; the v1 PRs carry theirs as PR
comments. If you keep v1 walkthroughs in your local learning folder, they can be added to
`docs/walkthroughs/` here. New walkthroughs for ports go there, one per PR.
