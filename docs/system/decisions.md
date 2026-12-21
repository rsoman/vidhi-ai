# Decisions in force

| ADR | Decides | Status |
|---|---|---|
| [0001](../adr/0001-plugin-and-reusable-workflows.md) | Packaging: plugin, reusable workflows and CLI under one tag; project settings and rule overrides; App identity | accepted, amended by 0003, superseded in part by 0007 |
| [0002](../adr/0002-ai-delivery-harness.md) | The team: role agents, handoffs through files, human gates, enforced guardrails | accepted |
| [0003](../adr/0003-amendments-to-adr-0001.md) | Amendments to 0001 from the port: `stack` rules, no unguarded team step, secrets, hook launcher, `httpx` | proposed (accepted by merging PR #16) |
| [0004](../adr/0004-setup-command-changes-github-through-gh.md) | The setup command reads and changes GitHub only through the owner's `gh`, after asking each time | proposed (accepted by merging) |
| [0005](../adr/0005-review-workflow-on-github.md) | The review on GitHub: `pull_request_target` caller, App token scope, settings from the default branch, limits and clean-up | proposed (accepted by merging), amended by 0008 |
| [0006](../adr/0006-package-layers-and-import-check.md) | Package layers for the Python code (`cli`, `services`, `config`, `adapters`, `core`), checked in CI by import-linter | proposed (accepted by merging) |
| [0007](../adr/0007-metrics-write-key.md) | The weekly metrics run writes its branch with a deploy key, passed by name from a default-branch environment | proposed (accepted by merging) |
| [0008](../adr/0008-actions-policy-for-pull-request-target.md) | A public repository allows the `pull_request_target` callers (review, architecture reminder) in an Actions policy | proposed, amended by 0009 |
| [0009](../adr/0009-architecture-review-needs-no-pull-request-event.md) | The architecture review's caller drops `pull_request_target`; only the review caller needs the Actions policy | proposed |
