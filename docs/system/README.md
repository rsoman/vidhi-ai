# vidhi-ai: how it is built today

The current description of the system, in engineer voice. ADRs record why; this folder records
what is there now. Each PR that changes code, workflows or the plugin updates the page it touches.

**Status today (2026-12-07):** designed in ADR 0001, nothing built yet. Each section says `planned`
or `built`.

- [architecture.md](architecture.md): context, parts, what stays in a project, identity and trust
  boundaries, how a step runs, versions
- [technical-design.md](technical-design.md): the pipeline, steps and roles, TDD and the freeze,
  findings loop, gates, labels, guardrails, run records and metrics, knowledge base, automation
- [decisions.md](decisions.md): the ADRs in force
