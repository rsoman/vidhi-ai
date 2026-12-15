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

## How a feature flows

Each box is a fresh Claude Code run in one role; the agents hand off only through GitHub. The
owner decides at the gates (marked GATE) and is the only one who merges.

```mermaid
flowchart TD
  issue[Issue] --> spec["Spec and ACs<br/>product-owner"]
  spec --> g1{{"GATE 1: /approve-spec"}}
  g1 -->|screens change| design["Design<br/>designer"] --> g1b{{"GATE 1b: approve design<br/>(planned, issue 17)"}}
  g1 -->|no screen change| tests
  g1b --> tests["Failing tests<br/>engineer"]
  tests --> rt["Review tests<br/>lead-engineer"] --> impl["Implement<br/>engineer"]
  impl --> rq["Review and QA<br/>lead-engineer, qa"] --> tri["Triage, fix<br/>engineer"]
  tri -->|"fix, at most 2 rounds"| rq
  tri -->|rejected finding| gd{{"GATE: owner rules on dispute"}}
  tri -->|no blocking finding| wt["Walkthrough<br/>CI requires it"] --> g2{{"GATE 2: owner merges"}}
```

Disputes are ruled with `harness-ledger move` today; ruling by PR comment is planned (#18). The
full pipeline, with every step, label and gate, is in
[`docs/system/technical-design.md`](docs/system/technical-design.md#pipeline).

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
