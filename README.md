# vidhi-ai

A harness for AI-assisted software development: a small AI delivery team (product owner, designer,
engineer, lead engineer, QA) with human gates, enforced guardrails and per-project metrics, that
any project can set up and extend.

It ships as a Claude Code plugin, GitHub reusable workflows and a Python CLI, all released under
one version tag. A project pins a version, keeps its own settings, secrets and data, and replaces
or extends the generic rules where it needs to.

Status: [v0.1.0](https://github.com/rsoman/vidhi-ai/releases/tag/v0.1.0) is released
(2026-12-14). What changed: [`CHANGELOG.md`](CHANGELOG.md). First project: Vaikhari
(`rsoman/vaikhari-ai`), not yet moved onto the harness.

## Set it up in a project

Follow the setup guide, [`docs/setup-guide.md`](docs/setup-guide.md), from a repository with no
harness files to a first team run. Its setup command adds the files after showing them:

```
uvx --from git+https://github.com/rsoman/vidhi-ai@vX.Y.Z harness-init
```

The guide's step 1 shortens this to `vidhi harness-init`, with the version kept in one user
variable, `VIDHI_VERSION`.

The committed `.claude/settings.json` adds the `vidhi` marketplace at the pinned tag and enables
the plugin, so every contributor's Claude Code gets the same version. `harness-doctor` checks the
files (the test guard workflow also runs it), `harness-doctor --github` the GitHub settings, and
`harness-rules show <role>` shows the rules each team member follows.

- What setting up must do: [`specs/001-adopt-the-harness.md`](specs/001-adopt-the-harness.md),
  [`specs/003-setup-guide-and-command.md`](specs/003-setup-guide-and-command.md)
- How it is built: [`docs/adr/0001-plugin-and-reusable-workflows.md`](docs/adr/0001-plugin-and-reusable-workflows.md)
