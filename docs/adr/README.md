# Architecture decision records

Copy `_template.md` to the next free number. Status starts as `proposed`; merging the PR that adds
a record accepts it. Never edit an accepted record: write a new one that supersedes or amends it.
Only the old record's status line changes, to name the new one.

| # | Title | Status |
|---|---|---|
| 0001 | [Deliver the harness as a Claude Code plugin and reusable workflows, pinned by one tag](0001-plugin-and-reusable-workflows.md) | accepted, amended by 0003, superseded in part by 0007 |
| 0002 | [AI delivery harness with role agents, human gates and enforced guardrails](0002-ai-delivery-harness.md) (carried over from Vaikhari ADR 0006) | accepted |
| 0003 | [Amendments to ADR 0001 made during the port](0003-amendments-to-adr-0001.md) | proposed (accepted by merging PR #16) |
| 0004 | [The setup command reads and changes GitHub through the owner's gh](0004-setup-command-changes-github-through-gh.md) | proposed |
| 0005 | [The review workflow on GitHub: trigger, token, limits and clean-up](0005-review-workflow-on-github.md) | proposed (accepted by merging), amended by 0008 |
| 0006 | [Package layers for vidhi's Python code, enforced in CI](0006-package-layers-and-import-check.md) | proposed |
| 0007 | [The weekly metrics run writes its branch with a deploy key](0007-metrics-write-key.md) | proposed |
| 0008 | [Public repositories allow the harness's pull_request_target callers in an Actions policy](0008-actions-policy-for-pull-request-target.md) | proposed, amended by 0009 |
| 0009 | [The architecture review needs no pull request event](0009-architecture-review-needs-no-pull-request-event.md) | proposed |
