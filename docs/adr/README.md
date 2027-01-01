# Architecture decision records

Copy `_template.md` to the next free number. Status starts as `proposed`; merging the PR that adds
a record accepts it. Never edit an accepted record: write a new one that supersedes or amends it.
Only the old record's status line changes, to name the new one.

| # | Title | Status |
|---|---|---|
| 0001 | [Deliver the harness as a Claude Code plugin and reusable workflows, pinned by one tag](0001-plugin-and-reusable-workflows.md) | accepted, amended by 0003 and 0010, superseded in part by 0007 |
| 0002 | [AI delivery harness with role agents, human gates and enforced guardrails](0002-ai-delivery-harness.md) (carried over from Vaikhari ADR 0006) | accepted, amended by 0010 |
| 0003 | [Amendments to ADR 0001 made during the port](0003-amendments-to-adr-0001.md) | accepted, amended by 0015 |
| 0004 | [The setup command reads and changes GitHub through the owner's gh](0004-setup-command-changes-github-through-gh.md) | accepted |
| 0005 | [The review workflow on GitHub: trigger, token, limits and clean-up](0005-review-workflow-on-github.md) | accepted, amended by 0008 |
| 0006 | [Package layers for vidhi's Python code, enforced in CI](0006-package-layers-and-import-check.md) | accepted, amended by 0014 |
| 0007 | [The weekly metrics run writes its branch with a deploy key](0007-metrics-write-key.md) | accepted |
| 0008 | [Public repositories allow the harness's pull_request_target callers in an Actions policy](0008-actions-policy-for-pull-request-target.md) | accepted, amended by 0009 |
| 0009 | [The architecture review needs no pull request event](0009-architecture-review-needs-no-pull-request-event.md) | accepted |
| 0010 | [A team run uses a Claude subscription or an API key, never both](0010-subscription-or-api-key.md) | proposed |
| 0011 | [On GitHub, the project's code runs in a Docker container without keys](0011-project-code-runs-in-a-container.md) | proposed |
| 0012 | [On GitHub, all of Claude runs inside the container](0012-claude-runs-inside-the-container.md) | superseded by 0013 |
| 0013 | [On GitHub, only the team's commands run inside the container](0013-only-the-teams-commands-run-in-the-container.md) | proposed |
| 0014 | [Entry points never import adapters](0014-entry-points-never-import-adapters.md) | proposed |
| 0015 | [Betterleaks for the secret search before publishing](0015-betterleaks-for-the-secret-search-before-publishing.md) | proposed |
