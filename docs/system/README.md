# vidhi-ai: how it is built today

The current description of the system, in engineer voice. ADRs record why; this folder records
what is there now. Each PR that changes code, workflows or the plugin updates the page it touches.

**Status today:** guard, test guard, settings and rule resolution built (port PR 2); the rest
planned. Each section says `planned` or `built`.

- [architecture.md](architecture.md): context, parts, what stays in a project, identity and trust
  boundaries, how a step runs, versions
- [technical-design.md](technical-design.md): the pipeline, steps and roles, TDD and the freeze,
  findings loop, gates, labels, guardrails, run records and metrics, knowledge base, automation,
  and the built components: guard, rule resolution, settings
- [decisions.md](decisions.md): the ADRs in force
