# vidhi-ai: how it is built today

The current description of the system, in engineer voice. ADRs record why; this folder records
what is there now. Each PR that changes code, workflows or the plugin updates the page it touches.

**Status today (2026-12-20):** built through spec 026: the v0.1.0 port, the setup command, review,
pipeline, metrics and architecture review on GitHub, the issue interview and the v0.2.0 fixes. Still
planned: the plan review (spec 012), the version move command (spec 013) and issues from a
requirements document (spec 015). Most GitHub workflows have not yet run in a project; each section
says what is unverified.

- [architecture.md](architecture.md): context, parts, what stays in a project, identity and trust
  boundaries, how a step runs, versions
- [technical-design.md](technical-design.md): the pipeline, steps and roles, TDD and the freeze,
  findings loop, gates, labels, guardrails, run records and metrics, the setup command and GitHub
  check, knowledge base, automation, and the built components: guard, rule resolution, settings
- [decisions.md](decisions.md): the ADRs in force
