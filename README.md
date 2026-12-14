# vidhi-ai

A harness for AI-assisted software development: a small AI delivery team (product owner, designer,
engineer, lead engineer, QA) with human gates, enforced guardrails and per-project metrics, that
any project can adopt and extend.

It ships as a Claude Code plugin, GitHub reusable workflows and a Python CLI, all released under
one version tag. A project pins a version, keeps its own settings, secrets and data, and replaces
or extends the generic rules where it needs to.

Status: [v0.1.0](https://github.com/rsoman/vidhi-ai/releases/tag/v0.1.0) is released
(2026-12-14). What changed and how to adopt: [`CHANGELOG.md`](CHANGELOG.md). First consumer:
Vaikhari (`rsoman/vaikhari-ai`), not yet adopted.

## Adopt it in a project

Copy `project-template/` into the project and fill in `.harness/project.toml`. The committed
`.claude/settings.json` adds the `vidhi` marketplace at the pinned tag and enables the plugin, so
every contributor's Claude Code gets the same version. To install it by hand instead:

```
/plugin install vidhi --marketplace rsoman/vidhi-ai
```

Then run `harness-doctor` in the project (the test guard workflow also runs it), and
`harness-rules show <role>` to see the rules each team member follows. The hooks need `uv` on
PATH: the first session installs vidhi into the plugin's data folder.

- What adoption must do: [`specs/001-adopt-the-harness.md`](specs/001-adopt-the-harness.md)
- How it is built: [`docs/adr/0001-plugin-and-reusable-workflows.md`](docs/adr/0001-plugin-and-reusable-workflows.md)
