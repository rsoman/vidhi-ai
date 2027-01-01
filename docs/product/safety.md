# Safety and control

What the team may and may not touch, who passes gates, and how the owner stays in control.

## Users

The project owner, who approves at the gates and merges; later, other approvers the project names.

## Journeys

- **Run the team.** The owner runs a step or the whole pipeline, by hand first and later from GitHub, as spec 002 describes. Everything the team posts shows up under the project's agent App, never the owner's. ([spec 001 journey 3](../../specs/001-adopt-the-harness.md#journeys))
- **Approve.** The owner passes a gate with a short comment. Only people named as approvers for that project can pass one. ([spec 001 journey 4](../../specs/001-adopt-the-harness.md#journeys))

A project run by one person works the same way. That person is the only approver: they pass gates
with their own comments and merge. The team's pull requests come from the project's agent App, not
from that person, so GitHub lets them approve and merge their own project's work. Pull requests the
person opens by hand are their own, and GitHub never lets an author approve their own pull request,
so the project's branch rule lets that person merge without a second approval (owner on the bypass
list) instead.

## Current criteria

| Id | Criterion | Source | Status |
|---|---|---|---|
| SAFE-1 | Each project names its own protected areas, owner-only areas and test folders. | [spec 001 AC11](../../specs/001-adopt-the-harness.md#acceptance-criteria) | built |
| SAFE-2 | The harness always protects its own settings, the project's harness settings and the project's workflows from the team, whatever the project's settings say. A project can add protected areas but cannot remove these. | [spec 001 AC12](../../specs/001-adopt-the-harness.md#acceptance-criteria) | built |
| SAFE-3 | A gate passes only on a comment from a person the project names as an approver. Agent runs post under the project's agent App, so nothing they post can count as an approval. | [spec 001 AC13](../../specs/001-adopt-the-harness.md#acceptance-criteria) | built |
| SAFE-4 | When the project names no approver, no gate passes and the harness says what to set. | [spec 001 AC14](../../specs/001-adopt-the-harness.md#acceptance-criteria) | built |
| SAFE-5 | A project can name more than one approver without any change to the harness. | [spec 001 AC15](../../specs/001-adopt-the-harness.md#acceptance-criteria) | built |
| SAFE-7 | The owner can run any single step, or run all steps up to the next gate, which says what the owner needs to do. Closed PRs and refused issues run nothing. | [spec 002 AC27](../../specs/002-harness-v1.md#acceptance-criteria) | built |
| SAFE-8 | A command naming an unknown finding changes nothing and replies with the open ones. | [spec 002 AC28](../../specs/002-harness-v1.md#acceptance-criteria) | built |
| SAFE-9 | Each team member can change only its own area. No team member can change the harness, its settings or the project rules. When in doubt the harness blocks. | [spec 002 AC29](../../specs/002-harness-v1.md#acceptance-criteria) | built |
| SAFE-10 | (v1.1) The pipeline starts when the owner labels an issue ready, runs one feature at a time, and can be switched off with one setting. | [spec 002 AC30](../../specs/002-harness-v1.md#acceptance-criteria) | built |
| SAFE-11 | No team member can approve or merge a pull request; only the owner merges. | [spec 002 AC24](../../specs/002-harness-v1.md#acceptance-criteria) | built |
| SAFE-12 | No team member can read, print or copy a secret file: environment files, private keys, SSH keys, the computer's GitHub sign-in, or any other file the project names as secret. The harness blocks it and says why. | [spec 001 AC25](../../specs/001-adopt-the-harness.md#acceptance-criteria) | built |
| SAFE-13 | A team run gets only the access its step needs: the team's own short-lived GitHub access and the Claude token, never the key that creates that access nor the owner's own sign-ins. | [spec 001 AC26](../../specs/001-adopt-the-harness.md#acceptance-criteria) | built |
| SAFE-14 | A pull request that adds a value that looks like a secret fails a check that names the file and line without repeating the value. | [spec 001 AC27](../../specs/001-adopt-the-harness.md#acceptance-criteria) | built |
| SAFE-15 | Anything the harness posts (comments, findings, run records) has values that look like secrets masked. | [spec 001 AC28](../../specs/001-adopt-the-harness.md#acceptance-criteria) | built |
| SAFE-16 | A team step started without a team role, however it was started, refuses to run and says how to start it properly. A person's own session, with no team step, is not limited. | [spec 001 AC29](../../specs/001-adopt-the-harness.md#acceptance-criteria) | built |
| SAFE-17 | The team role of a run is always set by the harness for that step, never taken from the person's environment. | [spec 001 AC30](../../specs/001-adopt-the-harness.md#acceptance-criteria) | built |
| SAFE-18 | A project can name a model for any step, which then always runs on it; steps not named use the project's model, and a project that names none runs as before. | [spec 008 AC1, AC2](../../specs/008-model-per-step.md#acceptance-criteria) | built |
| SAFE-19 | An unknown step or empty model in the step models stops the harness, naming the setting and the valid steps; a model Claude refuses fails the step before any work, naming step, model and setting. | [spec 008 AC3, AC4](../../specs/008-model-per-step.md#acceptance-criteria) | built |
| SAFE-20 | Each run's record names the model the step ran on and whether it came from the step's setting or the project's. | [spec 008 AC5](../../specs/008-model-per-step.md#acceptance-criteria) | built |
| SAFE-21 | A step with two roles runs both on the step's model; no team member can change the step models. | [spec 008 AC6, AC7](../../specs/008-model-per-step.md#acceptance-criteria) | built |
| SAFE-22 | The setup guide and the template show the setting and say stronger models use the subscription limits faster. | [spec 008 AC8](../../specs/008-model-per-step.md#acceptance-criteria) | built |
| SAFE-23 | An approver's ready label starts the pipeline on an issue; their `/approve-spec`, `/approve-design` and `/fix` continue it, and their rulings start one fix round once no dispute is left open. | [spec 011 AC1, AC2, AC3](../../specs/011-pipeline-on-github.md#acceptance-criteria) | built |
| SAFE-24 | The same label or comments from anyone else, the team, or Claude in an approver's session start nothing and use no Claude work. | [spec 011 AC4](../../specs/011-pipeline-on-github.md#acceptance-criteria) | built |
| SAFE-25 | Each step runs as its own run, exactly as by hand, until the next gate, where one comment says what the owner needs to do; it never passes a gate. | [spec 011 AC5, AC6](../../specs/011-pipeline-on-github.md#acceptance-criteria) | built |
| SAFE-26 | One feature at a time per project; others wait in order and say what they are queued behind. | [spec 011 AC7](../../specs/011-pipeline-on-github.md#acceptance-criteria) | built |
| SAFE-27 | A PR the pipeline is working on is not also reviewed by the automatic review. | [spec 011 AC8](../../specs/011-pipeline-on-github.md#acceptance-criteria) | built |
| SAFE-28 | A failed or refused step stops that feature and says why; a refused token or reached limit stops all further steps until the owner restarts. | [spec 011 AC9, AC10](../../specs/011-pipeline-on-github.md#acceptance-criteria) | built |
| SAFE-29 | Closed or refused work runs nothing and leaves the queue; the owner restarts a stopped feature by re-labelling or by the awaited gate comment. | [spec 011 AC11, AC12](../../specs/011-pipeline-on-github.md#acceptance-criteria) | built |
| SAFE-30 | One setting turns the pipeline off and on, off by default in a new project; turning it on does not replay missed events. | [spec 011 AC13, AC14](../../specs/011-pipeline-on-github.md#acceptance-criteria) | built |
| SAFE-31 | A shell started with its inline-code flag joined to other flags, or with a long option before it, has its inline code checked exactly like the plain form. | [spec 020 AC1, AC2](../../specs/020-guard-reads-every-shell-form.md#acceptance-criteria) | built |
| SAFE-32 | An interpreter named with a version number, a full path or the `.exe` ending is treated as that interpreter, and PowerShell and the Windows command prompt are checked the same way. | [spec 020 AC3 to AC5](../../specs/020-guard-reads-every-shell-form.md#acceptance-criteria) | built |
| SAFE-33 | Inline code the guard cannot read as text is blocked, with a reason that asks for the command to be written plainly; no reason repeats a secret. Code piped into a shell or interpreter, or handed to one by xargs, counts as unreadable too. | [spec 020 AC6, AC7](../../specs/020-guard-reads-every-shell-form.md#acceptance-criteria) | built |
| SAFE-34 | These forms run as before when there is nothing to block, and so does a shell or interpreter started without inline code, for every role. | [spec 020 AC8 to AC10](../../specs/020-guard-reads-every-shell-form.md#acceptance-criteria) | built |
| SAFE-35 | Every team step, however it is started, stops before the team does any work when the harness's plugin is not loaded in the run, saying so, naming the step and what to do; it changes nothing and still leaves a failed run record. | [spec 027 AC1 to AC3](../../specs/027-no-team-run-without-the-plugin.md#acceptance-criteria) | built |
| SAFE-36 | A team run that does not finish shows the team's last message, masked and cut to 2,000 characters before it is written anywhere, on GitHub in the run's log and locally in the terminal, or says there was none; a run that finishes shows nothing extra. | [spec 027 AC4 to AC7](../../specs/027-no-team-run-without-the-plugin.md#acceptance-criteria) | built |
| SAFE-37 | In a team run, every tool call the guard allows for the role goes ahead without anyone approving it, every call it blocks stays blocked, and a call the guard cannot answer for is not approved. | [spec 028 AC1 to AC3](../../specs/028-team-runs-may-use-their-tools.md#acceptance-criteria) | built |
| SAFE-38 | Every team run carries a base list that Claude Code itself refuses whatever the guard says (network tools other than the GitHub command, running as another user, changing the harness's protected files), and says so when it refuses; the owner's own sessions are unchanged. | [spec 028 AC4 to AC6](../../specs/028-team-runs-may-use-their-tools.md#acceptance-criteria) | built |
| SAFE-39 | Text handed to a command through a heredoc is never read as commands, so prose with apostrophes or quotes goes through; it is still checked for secrets and command substitution, and commands after it are checked as before. | [spec 029 AC1, AC2, AC5](../../specs/029-guard-reads-heredoc-text-as-text.md#acceptance-criteria) | built |
| SAFE-40 | A shell or interpreter handed a heredoc as input, or a heredoc that never ends, is blocked as code the guard cannot read. | [spec 029 AC3, AC4](../../specs/029-guard-reads-heredoc-text-as-text.md#acceptance-criteria) | built |
| SAFE-41 | Text in single quotes, or in a heredoc whose marker is in quotes, goes through whatever it holds; command substitution the shell would run stays blocked, with a reason that says how to pass the text. Changes SAFE-39. | [spec 051 AC8 to AC11](../../specs/051-a-step-says-ok-only-when-its-result-is-there.md#acceptance-criteria) | built |
| SAFE-42 | A blocked command stays blocked when it follows text that only looks like the start of a heredoc, or is written inside `eval` or as a git alias on the command line. | [spec 051 AC13](../../specs/051-a-step-says-ok-only-when-its-result-is-there.md#acceptance-criteria) | built |
| SAFE-43 | A step in which the guard did not start is not finished, and says so. | [spec 052 AC9](../../specs/052-setup-creates-the-labels.md#acceptance-criteria) | built |
| SAFE-44 | A project runs on a Claude subscription or on an API key, on GitHub and on a computer; with both, no team run starts and the message says to remove one; a run with only a key says it is billed to it. | [spec 060 AC1 to AC3](../../specs/060-api-key-or-subscription.md#acceptance-criteria) | built |
| SAFE-45 | The API key is given only to Claude, is never posted or stored, and the tests the team writes do not receive it. Changes SAFE-13. | [spec 060 AC6](../../specs/060-api-key-or-subscription.md#acceptance-criteria) | built |
| SAFE-46 | A refused key or one without credit is named as such and stops further pipeline steps; each run record says whether a subscription or an API key was used. | [spec 060 AC7, AC8](../../specs/060-api-key-or-subscription.md#acceptance-criteria) | built |
| SAFE-47 | Every test run the harness starts, on GitHub and on a computer, gets an empty home folder and no key, token or sign-in. Goes further than SAFE-45. | [spec 063 AC1, AC12](../../specs/063-test-runs-get-no-keys.md#acceptance-criteria) | built |
| SAFE-48 | On GitHub those runs happen in a throwaway container with no network and no way to the harness, the machine's files or the container service; each kind of test can have its own image and install command; packages are installed in an earlier container without keys, and settings for it come from the default branch. | [spec 063 AC2 to AC5](../../specs/063-test-runs-get-no-keys.md#acceptance-criteria) | built |
| SAFE-49 | On GitHub, with no image named by digest, no container service, or a failed install, the step stops and says what to do; tests never run outside a container, and a run stopped at a limit proves nothing. | [spec 063 AC6 to AC9](../../specs/063-test-runs-get-no-keys.md#acceptance-criteria) | built |
| SAFE-50 | On GitHub, tests can use services such as a database, each started fresh and removed, reachable by the tests and by nothing else. | [spec 065 AC1 to AC7](../../specs/065-tests-can-use-a-database.md#acceptance-criteria) | built |
| SAFE-51 | Service images need a digest; on a computer the owner runs the service; the team's own runs reach them inside the team's container (spec 066). | [spec 065 AC8 to AC11](../../specs/065-tests-can-use-a-database.md#acceptance-criteria) | built |
| SAFE-52 | On GitHub, the team's commands run in a container that holds no key and reaches only the project's listed websites and services; web fetch and search are refused, a guard keeps the file tools to the step's folders, refused websites are named, and setup suggests the package sites to list. | [spec 066 AC1 to AC6, AC12, AC13](../../specs/066-team-commands-run-in-a-box.md#acceptance-criteria) | built |
| SAFE-53 | The team's GitHub work, tests and harness commands still work, nothing written in the container runs outside it, and a broken way in stops every command, file read and file change. | [spec 066 AC7 to AC11](../../specs/066-team-commands-run-in-a-box.md#acceptance-criteria) | built |
| SAFE-54 | The harness writes a project rule only from an approver's `/add-rule`, only by adding a line, and only in a pull request the owner merges. | [spec 082 AC10, AC11](../../specs/082-plans-follow-written-design-rules.md#acceptance-criteria) | planned |

## History

| Id | Former wording | Source | Replaced by | When |
|---|---|---|---|---|
| SAFE-6 | Only the owner can pass a gate or merge: gate commands from anyone else are ignored, and no team member can merge. | [spec 002 AC24](../../specs/002-harness-v1.md#acceptance-criteria) | SAFE-3, SAFE-5 (gates: approvers the project names, possibly several); SAFE-11 (merging) | owner, 2026-12-07 |
