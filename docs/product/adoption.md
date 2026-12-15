# Setting up and upgrading

A project, new or existing, uses the harness without copying it, pins a version, and upgrades in one PR.

## Users

The project owner, who sets the harness up in the project, approves at the gates and merges; later, other approvers the project names. The harness maintainer, who releases versions.

## Journeys

- **Adopt.** The owner adds a few small files to the project: which harness version to use, the project's settings and the workflows that call the harness. No harness code is copied. The next session in that project has the team's commands. ([spec 001 journey 1](../../specs/001-adopt-the-harness.md#journeys))
- **Set up.** An owner new to the harness follows one guide from a repository with no harness files to a first team run. A setup command adds the files after showing them, and can apply the GitHub settings after asking each time. A health check names anything missing. ([spec 003 journeys](../../specs/003-setup-guide-and-command.md#journeys))
- **Upgrade.** A new harness version is released with notes on what changed and what a project must do. The owner upgrades in one PR. A project that does nothing stays on its version. ([spec 001 journey 5](../../specs/001-adopt-the-harness.md#journeys))
- **Move to another version.** The owner runs one command of the version they want; it changes every place that names the harness version together, shows what the release notes ask of the project, and writes only on the owner's yes. ([spec 013 journeys](../../specs/013-move-to-another-version.md#journeys))

## Current criteria

| Id | Criterion | Source | Status |
|---|---|---|---|
| ADOPT-1 | A project adopts the harness by adding its settings, the version it uses and the workflows that call the harness. It copies no harness code, agents, commands or generic rules. | [spec 001 AC1](../../specs/001-adopt-the-harness.md#acceptance-criteria) | built |
| ADOPT-2 | A project uses exactly the version it names. A newer release changes nothing in that project until the owner changes the version. | [spec 001 AC2](../../specs/001-adopt-the-harness.md#acceptance-criteria) | built |
| ADOPT-3 | When the versions a project names in its different places do not match, the project's checks fail before merge and name each place and the version found there. | [spec 001 AC3](../../specs/001-adopt-the-harness.md#acceptance-criteria) | built |
| ADOPT-4 | When the project's settings are missing or invalid, the harness runs nothing and says which setting is wrong and where. | [spec 001 AC4](../../specs/001-adopt-the-harness.md#acceptance-criteria) | built |
| ADOPT-5 | Each release has one version number for everything it contains, and notes that say what changed and what a project must do to upgrade. A change that needs projects to act is marked as breaking. | [spec 001 AC18](../../specs/001-adopt-the-harness.md#acceptance-criteria) | built |
| ADOPT-6 | Upgrading a project is one PR in that project. | [spec 001 AC19](../../specs/001-adopt-the-harness.md#acceptance-criteria) | planned |
| ADOPT-7 | The guide takes an owner new to the harness, in order, from a repository with no harness files to a first team run on a small issue. Each step says what it is for and how to tell that it worked. | [spec 003 AC1](../../specs/003-setup-guide-and-command.md#acceptance-criteria) | planned |
| ADOPT-8 | The guide says that each owner creates their own agent App, which permissions it needs (repository contents, issues and pull requests, read and write; no workflows; no webhook), and that it is installed only on the owner's own projects. | [spec 003 AC2](../../specs/003-setup-guide-and-command.md#acceptance-criteria) | planned |
| ADOPT-9 | The guide keeps the agent App's private key on the owner's computer only. It says to add a secret to GitHub only when a harness workflow of the version in use needs it, and names that workflow. | [spec 003 AC3](../../specs/003-setup-guide-and-command.md#acceptance-criteria) | planned |
| ADOPT-10 | The guide lists every GitHub setting the harness version needs, with its name and what goes in it. A setting that a harness workflow of that version reads and the guide does not list fails the harness's own checks. | [spec 003 AC4](../../specs/003-setup-guide-and-command.md#acceptance-criteria) | planned |
| ADOPT-11 | The guide and the setup command both tell the owner that every project on one computer must use the same harness version, and that moving one project to another version means moving them all. | [spec 003 AC5](../../specs/003-setup-guide-and-command.md#acceptance-criteria) | planned |
| ADOPT-12 | The release notes' setup steps point to the guide instead of repeating them, so the two cannot disagree. | [spec 003 AC6](../../specs/003-setup-guide-and-command.md#acceptance-criteria) | planned |
| ADOPT-13 | The owner runs the setup command of the version they want from the project folder, without installing the harness first. Every place in the written files that names the harness version names that same version. | [spec 003 AC7](../../specs/003-setup-guide-and-command.md#acceptance-criteria) | planned |
| ADOPT-14 | The command suggests the project's stack from what the repository holds, and asks for the test folders, the protected areas and the approvers, offering what it found as the default. In a new, empty repository it has nothing to suggest and asks without a default. It takes the repository's name from its GitHub remote, and asks when there is none. | [spec 003 AC8](../../specs/003-setup-guide-and-command.md#acceptance-criteria) | planned |
| ADOPT-15 | Before writing, the command lists every file it will add. It writes nothing unless the owner confirms. Declining leaves the folder exactly as it was. | [spec 003 AC9](../../specs/003-setup-guide-and-command.md#acceptance-criteria) | planned |
| ADOPT-16 | When a file the command needs already exists, it adds the harness's entries to it and keeps every entry the project already had, unchanged. It shows the merged file before writing, so the owner never has to merge by hand. A file the harness owns whole that already exists is left as it is and named. Run again after a partial setup, it adds only what is missing. | [spec 003 AC10](../../specs/003-setup-guide-and-command.md#acceptance-criteria) | planned |
| ADOPT-17 | After writing, the command runs the health check and shows its result. The files it writes pass the health check as written. | [spec 003 AC11](../../specs/003-setup-guide-and-command.md#acceptance-criteria) | planned |
| ADOPT-18 | Outside a git repository, the command stops, says why and writes nothing. | [spec 003 AC12](../../specs/003-setup-guide-and-command.md#acceptance-criteria) | planned |
| ADOPT-19 | Every question can be answered up front, so the command can run with no questions. An answer that is missing then stops it, naming the answer, before anything is written. | [spec 003 AC13](../../specs/003-setup-guide-and-command.md#acceptance-criteria) | planned |
| ADOPT-20 | After the files, the command asks whether to apply the GitHub settings now or by hand from the guide. Choosing by hand changes nothing on GitHub and names the guide section to follow. | [spec 003 AC14](../../specs/003-setup-guide-and-command.md#acceptance-criteria) | planned |
| ADOPT-21 | When applying, the command shows each change (the setting, its value today and its new value) and asks before each one. It makes only the changes the owner confirms, and ends by saying which were made and which were skipped. | [spec 003 AC15](../../specs/003-setup-guide-and-command.md#acceptance-criteria) | planned |
| ADOPT-22 | The settings the command can apply are the approvers, the agent App's name, and the default branch's protection: changes only through a PR, one approval, the harness checks must pass, and only the owner may bypass. | [spec 003 AC16](../../specs/003-setup-guide-and-command.md#acceptance-criteria) | planned |
| ADOPT-23 | The command never sets, reads, prints or stores a private key or token. None reaches a file, a log, a commit or the screen. | [spec 003 AC17](../../specs/003-setup-guide-and-command.md#acceptance-criteria) | planned |
| ADOPT-24 | When GitHub refuses a change, for example because the owner is not signed in or lacks the right, the command names the change and the reason, keeps the changes already made, and can be run again to finish. | [spec 003 AC18](../../specs/003-setup-guide-and-command.md#acceptance-criteria) | planned |
| ADOPT-25 | When asked, the health check also reports each setting from ADOPT-10 that is missing or wrong on GitHub for the project's repository: the variables, the default branch's protection, the required checks, and whether the agent App is installed. It reports secrets by name only, never by value. | [spec 003 AC19](../../specs/003-setup-guide-and-command.md#acceptance-criteria) | planned |
| ADOPT-26 | When it cannot reach GitHub or lacks the right to read a setting, the health check names the check it could not run and does not pass it. | [spec 003 AC20](../../specs/003-setup-guide-and-command.md#acceptance-criteria) | planned |
| ADOPT-27 | The owner runs the command of the version they want from the project folder; it changes every place naming the harness version, together, and nothing else in those files. | [spec 013 AC1, AC2](../../specs/013-move-to-another-version.md#acceptance-criteria) | planned |
| ADOPT-28 | Before writing, the command shows today's version, each change, and what the release notes between the two versions ask of a project, breaking changes named; it writes only on the owner's yes. | [spec 013 AC3, AC4](../../specs/013-move-to-another-version.md#acceptance-criteria) | planned |
| ADOPT-29 | After writing, the command runs the health check and says every project on the computer must move too, and what to do for the new version to load. | [spec 013 AC5](../../specs/013-move-to-another-version.md#acceptance-criteria) | planned |
| ADOPT-30 | When the places already disagree, the command names each place and version, then brings them all to the version asked for. | [spec 013 AC6](../../specs/013-move-to-another-version.md#acceptance-criteria) | planned |
| ADOPT-31 | An unknown or unreleased version stops the command before writing; a project already on that version is left unchanged. | [spec 013 AC7, AC9](../../specs/013-move-to-another-version.md#acceptance-criteria) | planned |
| ADOPT-32 | Moving to an older version is allowed, with the release notes between the two shown. | [spec 013 AC8](../../specs/013-move-to-another-version.md#acceptance-criteria) | planned |
| ADOPT-33 | A place that cannot be read or changed stops the command with nothing written; outside a project on the harness it points to the setup command. | [spec 013 AC10, AC11](../../specs/013-move-to-another-version.md#acceptance-criteria) | planned |
| ADOPT-34 | The guide, the release notes and the health check tell the owner to use the command, not to edit pins by hand. | [spec 013 AC12](../../specs/013-move-to-another-version.md#acceptance-criteria) | planned |

## History

None yet.
