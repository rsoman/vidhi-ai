# Adopting and upgrading

A project uses the harness without copying it, pins a version, and upgrades in one PR.

## Users

The project owner, who approves at the gates and merges; later, other approvers the project names. The harness maintainer, who releases versions.

## Journeys

- **Adopt.** The owner adds a few small files to the project: which harness version to use, the project's settings and the workflows that call the harness. No harness code is copied. The next session in that project has the team's commands. ([spec 001 journey 1](../../specs/001-adopt-the-harness.md#journeys))
- **Upgrade.** A new harness version is released with notes on what changed and what a project must do. The owner upgrades in one PR. A project that does nothing stays on its version. ([spec 001 journey 5](../../specs/001-adopt-the-harness.md#journeys))

## Current criteria

| Id | Criterion | Source | Status |
|---|---|---|---|
| ADOPT-1 | A project adopts the harness by adding its settings, the version it uses and the workflows that call the harness. It copies no harness code, agents, commands or generic rules. | [spec 001 AC1](../../specs/001-adopt-the-harness.md#acceptance-criteria) | planned |
| ADOPT-2 | A project uses exactly the version it names. A newer release changes nothing in that project until the owner changes the version. | [spec 001 AC2](../../specs/001-adopt-the-harness.md#acceptance-criteria) | planned |
| ADOPT-3 | When the versions a project names in its different places do not match, the project's checks fail before merge and name each place and the version found there. | [spec 001 AC3](../../specs/001-adopt-the-harness.md#acceptance-criteria) | planned |
| ADOPT-4 | When the project's settings are missing or invalid, the harness runs nothing and says which setting is wrong and where. | [spec 001 AC4](../../specs/001-adopt-the-harness.md#acceptance-criteria) | planned |
| ADOPT-5 | Each release has one version number for everything it contains, and notes that say what changed and what a project must do to upgrade. A change that needs projects to act is marked as breaking. | [spec 001 AC18](../../specs/001-adopt-the-harness.md#acceptance-criteria) | planned |
| ADOPT-6 | Upgrading a project is one PR in that project. | [spec 001 AC19](../../specs/001-adopt-the-harness.md#acceptance-criteria) | planned |

## History

None yet.
