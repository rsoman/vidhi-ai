# Adopting and upgrading

A project uses the harness without copying it, pins a version, and upgrades in one PR.

## Current criteria

| Id | Criterion | Source | Status |
|---|---|---|---|
| ADOPT-1 | A project adopts the harness by adding its settings, the version it uses and the workflows that call the harness. It copies no harness code, agents, commands or generic rules. | spec 001 AC1 | planned |
| ADOPT-2 | A project uses exactly the version it names. A newer release changes nothing in that project until the owner changes the version. | spec 001 AC2 | planned |
| ADOPT-3 | When the versions a project names in its different places do not match, the project's checks fail before merge and name each place and the version found there. | spec 001 AC3 | planned |
| ADOPT-4 | When the project's settings are missing or invalid, the harness runs nothing and says which setting is wrong and where. | spec 001 AC4 | planned |
| ADOPT-5 | Each release has one version number for everything it contains, and notes that say what changed and what a project must do to upgrade. A change that needs projects to act is marked as breaking. | spec 001 AC18 | planned |
| ADOPT-6 | Upgrading a project is one PR in that project. | spec 001 AC19 | planned |

## History

None yet.
