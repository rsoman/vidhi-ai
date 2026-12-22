# 001: Adopt the harness in any project

- **Status:** approved (owner, 2026-12-07, PR #1). Delivered in v0.1.0 (2026-12-14) except the
  Vaikhari adoption (AC22); per-criterion status is in `docs/product/`.
- **Owner:** Claude-generated
- **Phase:** MVP (v0.1.0 by 13 Dec 2026)
- **Technical plan:** none. The architecture is ADR 0001; each ported part gets its own plan.
- **Decision record:** ADR 0001.

## Goal

Any software project can hand its features and bugs to the same small AI delivery team (product
owner, designer, engineer, lead engineer, QA) without copying the team into its own repository.
The project picks a version of the harness, keeps its own settings, secrets, data and product
rules, and adds or replaces the generic rules where it needs to. Harness work and product work are
discussed, reviewed and released apart. Vaikhari is the first project to adopt it, and its real
features are how we find out whether it works.

## Who it is for

- **The project owner**, who adopts the harness, approves at its gates and merges. Today that is
  Ravi, working alone 10 to 15 hours a week, on Windows.
- **Later contributors** to a project, who may approve some gates.
- **The harness maintainer** (also Ravi), who changes the harness and releases versions.

## Out of scope

- What the team does inside a feature (roles, steps, gates, findings loop, metrics). That is the
  harness v1 spec, carried over from Vaikhari as spec 002 unchanged in substance.
- Running the harness on its own repository. Not until the MVP is done. (Changed by the owner on
  2026-12-22: the owner may run it here before then. Issue #164 is the first such run.)
- Rules for stacks other than Python and TypeScript with React. The structure allows more; none
  are written yet.
- Metrics in a database, a documentation website, a public plugin listing.
- Any project other than Vaikhari. No feature is added for a second project until one exists.

## Journeys

1. **Adopt.** The owner adds a few small files to the project: which harness version to use, the
   project's settings and the workflows that call the harness. No harness code is copied. The
   next session in that project has the team's commands.
2. **Tune the rules.** The owner reads the generic rules, then replaces one with the project's own
   version, adds project points to another, or adds rules for a language or framework the harness
   does not cover. The project lists the languages and frameworks it uses (its stack), and only
   their rules load. Before running anything, the owner can see exactly which rules each team member will
   follow.
3. **Run the team.** The owner runs a step or the whole pipeline, by hand first and later from
   GitHub, as spec 002 describes. Everything the team posts shows up under the team's own
   identity, never the owner's.
4. **Approve.** The owner passes a gate with a short comment. Only people named as approvers for
   that project can pass one.
5. **Upgrade.** A new harness version is released with notes on what changed and what a project
   must do. The owner upgrades in one PR. A project that does nothing stays on its version.
6. **Change the harness.** The maintainer changes the harness in its own repository, spec first,
   reviewed like any product change, then releases a version.
7. **Move Vaikhari over.** Vaikhari's v1 harness work is carried into the harness repository with
   its tests. Vaikhari then keeps only its product rules and one decision record naming the
   harness version it uses.

## Assumptions

Confirmed by the owner on 2026-12-07 unless marked.

- One harness version per computer at a time. Two local projects on different versions are not
  supported yet (owner, Q8).
- One approver per project for now, while the settings already allow a list (owner, Q9).
- Agent runs use the owner's Claude Pro subscription, so all projects share its usage limits
  (ADR 0006 in Vaikhari).

## Acceptance criteria

Sources: the owner's brief and answers of 2026-12-07 (decisions 1 to 8, Q1 to Q14), quoted in the
description of the PR that adds this spec; Vaikhari spec 014 and ADR 0006. "Floor" marks a risk
raised on decision 4 in that thread, which the owner confirms or refuses at this AC gate.

### Adopt and pin

- **AC1** A project adopts the harness by adding its settings, the version it uses and the
  workflows that call the harness. It copies no harness code, agents, commands or generic rules.
  (brief, decision 1)
- **AC2** A project uses exactly the version it names. A newer release changes nothing in that
  project until the owner changes the version. (brief, decision 1)
- **AC3** When the versions a project names in its different places do not match, the project's
  checks fail before merge and name each place and the version found there. (Q6)
- **AC4** When the project's settings are missing or invalid, the harness runs nothing and says
  which setting is wrong and where. (spec 014 AC35)

### Rules

- **AC5** The harness ships generic rules for each role, for writing, for testing and review, and
  for Python and for TypeScript with React. (brief, Q11)
- **AC6** A project can replace a generic rule with its own, add project points to a generic rule,
  or add a rule for a language or framework the harness does not cover. Only the rules for the
  languages and frameworks the project lists (its stack) apply. (brief, decision 2, Q10, Q11;
  stack, owner review of PR 3, 2026-12-07)
- **AC7** A project that both replaces and adds to the same rule is stopped with a message naming
  the rule, rather than the harness guessing which wins. (Q10)
- **AC8** The owner can list the exact rules a team member will follow in that project, with where
  each came from, before running anything. (Q10)
- **AC9** Rules that must hold in every agent run, such as the writing register, apply to every
  agent run without being asked for, and never to the owner's own sessions. (Q12)
- **AC10** Every team run records the harness version and which rules it used, so metrics compare
  runs under the same harness and rules. (spec 014 AC31)

### Safety

- **AC11** Each project names its own protected areas, owner-only areas and test folders. (brief,
  decision 4)
- **AC12** The harness always protects its own settings, the project's harness settings and the
  project's workflows from the team, whatever the project's settings say. A project can add
  protected areas but cannot remove these. (Floor, decision 4)
- **AC13** A gate passes only on a comment from a person the project names as an approver. Agent
  runs post under the team's own identity, so nothing they post can count as an approval. (Q5)
- **AC14** When the project names no approver, no gate passes and the harness says what to set.
  (spec 014 AC24)
- **AC15** A project can name more than one approver without any change to the harness. (Q9)

### Isolation

- **AC16** Each project keeps its own secrets, team identity install, approvers, findings records,
  run records and metrics. The harness never reads or writes one project's data in another.
  (brief, decisions 3 and 5)
- **AC17** In GitHub, two projects on different harness versions each run their own version.
  (brief, decision 1)

### Releases

- **AC18** Each release has one version number for everything it contains, and notes that say what
  changed and what a project must do to upgrade. A change that needs projects to act is marked as
  breaking. (Q6)
- **AC19** Upgrading a project is one PR in that project. (Q6)

### Moving Vaikhari over

- **AC20** The v1 harness work in Vaikhari is carried into the harness repository with its tests,
  one reviewed PR at a time. The original Vaikhari PRs are closed with a link to their successor
  only after the owner says so. (brief, decision 6, Q13)
- **AC21** The harness v1 spec, its decision record and its walkthroughs live in the harness
  repository. Vaikhari keeps its product specs, product decisions, design and one decision record
  naming the harness version it uses. (brief, decision 7)
- **AC22** Vaikhari's first feature after the move runs through the adopted harness, and what goes
  wrong is filed as harness issues, not patched in Vaikhari. (brief, decision 8)

### The harness repository itself

- **AC23** Changes to the harness follow the same rules as product work: spec first, strict TDD,
  owner review and an independent reviewer on every PR, nothing merged without the owner. (brief)
- **AC24** Numbering of specs, decision records, plans and walkthroughs starts again at 1 in the
  harness repository. (Q4)

### Secrets

Added in the owner's review of PR 3 (2026-12-07).

- **AC25** No team member can read, print or copy a secret file: environment files, private keys,
  SSH keys, the computer's GitHub sign-in, or any other file the project names as secret. The
  harness blocks it and says why.
- **AC26** A team run gets only the access its step needs: the team's own short-lived GitHub access
  and the Claude token. It never gets the key that creates that access, nor the owner's own
  sign-ins.
- **AC27** A pull request that adds a value that looks like a secret, such as a private key or an
  access token, fails a check that names the file and line without repeating the value.
- **AC28** Anything the harness posts (comments, findings, run records) has values that look like
  secrets masked.

### No unguarded team step

Added in the owner's review of PR 4 (2026-12-07).

- **AC29** A team step started without a team role, however it was started, refuses to run and
  says how to start it properly. A person's own session, with no team step, is not limited.
- **AC30** The team role of a run is always set by the harness for that step, never taken from the
  person's environment, so a leftover setting cannot widen what a team member may do.

## Decisions

- ADR 0001: delivery as a Claude Code plugin plus GitHub reusable workflows, pinned by one tag.
- Owner brief of 2026-12-07 (decisions 1 to 8) and answers to Q1 to Q14 in the vidhi-ai design
  thread.
- Owner review of PR 3, 2026-12-07: AC25 to AC28 (secrets) approved; rule lists named by stack.
- Owner review of PR 4, 2026-12-07: AC29 and AC30 (no unguarded team step) approved, option A.
- Carried over: Vaikhari spec 014 (becomes spec 002) and ADR 0006 (becomes ADR 0002).
