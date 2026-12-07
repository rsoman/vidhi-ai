# vidhi-ai

A harness for AI-assisted software development: a small AI delivery team (product owner, designer,
engineer, lead engineer, QA) with human gates, enforced guardrails and per-project metrics, that
any project can adopt and extend.

It ships as a Claude Code plugin, GitHub reusable workflows and a Python CLI, all released under
one version tag. A project pins a version, keeps its own settings, secrets and data, and replaces
or extends the generic rules where it needs to.

Status: design. Not usable yet. First consumer: Vaikhari (`rsoman/language-tutor-bot`).

- What adoption must do: [`specs/001-adopt-the-harness.md`](specs/001-adopt-the-harness.md)
- How it is built: [`docs/adr/0001-plugin-and-reusable-workflows.md`](docs/adr/0001-plugin-and-reusable-workflows.md)
