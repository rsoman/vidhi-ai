# vidhi-ai: how it is built today

The current description of the system, in engineer voice. ADRs record why; this folder records
what is there now. Each PR that changes code, workflows or the plugin updates the page it touches.

**Status today:** v0.1.0 built (ports 2 to 8); the setup command and the GitHub check built (spec 003); the rest
planned. Each section says `planned` or `built`.

- [architecture.md](architecture.md): context, parts, what stays in a project, identity and trust
  boundaries, how a step runs, versions
- [technical-design.md](technical-design.md): the pipeline, steps and roles, TDD and the freeze,
  findings loop, gates, labels, guardrails, run records and metrics, the setup command and GitHub
  check, knowledge base, automation, and the built components: guard, rule resolution, settings
- [decisions.md](decisions.md): the ADRs in force
