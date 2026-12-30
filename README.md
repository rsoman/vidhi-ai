# vidhi-ai

A harness for AI-assisted software development: a small AI delivery team (product owner, designer,
engineer, lead engineer, QA) with human gates, enforced guardrails and per-project metrics, that
any project can set up and extend.

It ships as a Claude Code plugin, GitHub reusable workflows and a Python CLI, all released under
one version tag. A project pins a version, keeps its own settings, secrets and data, and replaces
or extends the generic rules where it needs to.

## Status

- **Latest release:** [v0.2.0](https://github.com/rsoman/vidhi-ai/releases/tag/v0.2.0), a trial.
- **On `main`, not released yet (0.3.0):** see the [changelog](CHANGELOG.md). This page describes
  `main`, so parts of it, such as `harness-move` and the plan challenge, are not in v0.2.0.
- **Known risk in v0.2.0:** a `.mcp.json` file in a branch can start a program that sees a team
  run's secrets. It is fixed on `main`.
- **Not yet run for real on `main`:** the team's commands run in a container on GitHub, checked so
  far only with a stand-in model. See the known limits in the changelog.
- **Not yet tried:** no second project uses the harness yet, much of the GitHub side has not run
  in one, and no architecture review on GitHub has finished successfully. The first project will be
  Vaikhari.

## What you need to use it

- A Claude subscription, and Claude Code 2.1.295 or later.
- `git`, [`uv`](https://docs.astral.sh/uv/getting-started/installation/) and the GitHub CLI `gh`.
- A GitHub repository you administer, and your own GitHub App for the team to post under.

## Quick start

Follow the [setup guide for v0.2.0](https://github.com/rsoman/vidhi-ai/blob/v0.2.0/docs/setup-guide.md).
In short:

1. Install the tools and sign in with `gh auth login` (step 1).
2. Create your GitHub App, keep its key outside the repository and set the three variables (steps 2
   and 3).
3. In your project folder, run the setup command and answer its questions (step 4):

   ```
   uvx --from git+https://github.com/rsoman/vidhi-ai@v0.2.0 harness-init
   ```

4. Check the files, set up GitHub and run a first small issue (steps 5 to 8).

To change the harness itself, see [`CONTRIBUTING.md`](CONTRIBUTING.md).

## How a feature flows

Each box is a fresh Claude Code run in one role; the agents hand off only through GitHub. The
owner decides at the gates (marked GATE) and is the only one who merges.
In the diagram, the **bold** line in a box is the step and the *italic* line says who does it.

```mermaid
flowchart TD
  idea[Rough line] --> interview["<b>Issue interview</b><br/><i>by product-owner</i>"] --> issue[Issue]
  issue --> spec["<b>Spec and ACs</b><br/><i>by product-owner</i>"]
  spec --> g1{{"GATE 1: /approve-spec"}}
  g1 -->|screens change| design["<b>Design</b><br/><i>by designer</i>"] --> g1b{{"GATE 1b: /approve-design"}}
  g1 -->|no screen change| plan
  g1b --> plan["<b>Plan</b><br/><i>by engineer</i>"] --> pc["<b>Plan challenge</b><br/><i>by lead-engineer</i>"]
  pc -->|findings| plan
  pc -->|no open finding| g1c{{"GATE 1c: /approve-plan"}}
  g1c --> tests["<b>Failing tests</b><br/><i>by engineer</i>"]
  tests --> rt["<b>Review tests</b><br/><i>by lead-engineer</i>"] --> impl["<b>Implement</b><br/><i>by engineer</i>"]
  impl --> rq["<b>Review, then QA</b><br/><i>by lead-engineer, qa</i>"] --> tri["<b>Triage, fix</b><br/><i>by engineer</i>"]
  tri -->|"fix, at most 2 rounds"| rq
  tri -->|rejected finding| gd{{"GATE: owner rules on dispute"}}
  tri -->|nothing open| ps["<b>Page status</b><br/><i>by the harness</i>"] --> g2{{"GATE 2: owner merges"}}
  g2 -.- wt["<b>Walkthrough</b><br/><i>when the owner asks</i>"]
```

The owner rules on a dispute with a PR comment, `/uphold R3` or `/dismiss R3: reason`. Each step
runs on the owner's computer (`harness-step <step> <number>` or `/vidhi:run`), or on GitHub: every
ready PR gets the independent review on its own, and with the pipeline switched on an approver's
`ready` label and gate comments run the steps up to the next gate. An approver can also start a
review of the whole codebase, the architecture review. The full pipeline, with every step, label
and gate, is in [`docs/system/technical-design.md`](docs/system/technical-design.md#pipeline), and
what each part does today in [`docs/product/`](docs/product/README.md).

## Set it up in a project

Follow the setup guide, [`docs/setup-guide.md`](docs/setup-guide.md), from a repository with no
harness files to a first team run. Its setup command adds the files after showing them:

```
uvx --from git+https://github.com/rsoman/vidhi-ai@vX.Y.Z harness-init
```

The guide's step 1 shortens this to `vidhi harness-init`, with the version kept in one user
variable, `VIDHI_VERSION`.

To move a project to another version, run that version's `harness-move` in it instead of editing
the version pins by hand.

The committed `.claude/settings.json` adds the `vidhi` marketplace at the pinned tag and enables
the plugin, so every contributor's Claude Code gets the same version. `harness-doctor` checks the
files (the test guard workflow also runs it), `harness-doctor --github` the GitHub settings, and
`harness-rules show <role>` shows the rules each team member follows.

- What setting up must do: [`specs/001-adopt-the-harness.md`](specs/001-adopt-the-harness.md),
  [`specs/003-setup-guide-and-command.md`](specs/003-setup-guide-and-command.md)
- How it is built: [`docs/adr/0001-plugin-and-reusable-workflows.md`](docs/adr/0001-plugin-and-reusable-workflows.md)
