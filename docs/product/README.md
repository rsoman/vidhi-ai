# vidhi-ai: what it does today

The current description of the harness as a product, per capability, in plain language. Specs and
plans are the changes that produce it; this folder is the result. Each criterion keeps a stable id
(`ADOPT-1`) and names the spec AC it came from. When a spec changes a criterion, the page is updated
in the same PR and the old wording moves to the page's History.

**Status today (2026-12-30):** mostly built, per criterion below. Every criterion is `planned` until the PR
that delivers it merges; then it becomes `built`. The latest release is v0.3.0; its
[changelog](../../CHANGELOG.md) section lists what has not run for real. Still planned: issues
from a requirements document (spec 015), the design check of built screens (DES-3), and parts of
the knowledge base (KB-2 to KB-4). `built` means built and tested in this repository; much of the
GitHub side has not yet run in a second project.

## Words used

These words mean one thing each, in every spec, page and decision record of the harness.

| Word | Means | Never means |
|---|---|---|
| **harness** (vidhi-ai) | The product this repository builds: the plugin, the reusable workflows and the command-line tools, released together under one version. | A project. |
| **harness repository** | `rsoman/vidhi-ai`, where the harness is changed and released. | A project, even when it later runs the harness on itself. |
| **project** | An application repository that uses the harness: a new one built from scratch with the team, or an existing one moved onto the harness, such as Vaikhari (`rsoman/vaikhari-ai`). Its code, settings, secrets and data are its own. | The harness or the harness repository. |
| **owner** | The person who sets the harness up in a project, approves at its gates and merges its PRs. One per project. Setting up the GitHub side needs admin rights on the repository. | The harness maintainer, unless that person is also the project's owner. |
| **maintainer** | The person who changes the harness and releases versions. | |
| **approver** | A person a project names as able to pass its gates. The owner is one. | An AI agent. |
| **team** | The AI roles that work on a project: product owner, designer, engineer, lead engineer, QA. | People. |
| **agent App** | The project's own GitHub App, under whose name the team posts. Each project's owner creates one. | One App shared by all projects. |
| **requirements document** | An optional Markdown document in a project, such as a PRD, that says what the owner wants the product to do. The product owner turns it into issues; after that, the specs and product pages describe the product. | The product pages, which say what the product does today. |
| **version** | A release of the harness, such as v0.1.0, that a project pins. | The project's own version. |
| **spec PR** | A PR that adds or changes a spec and changes nothing but specs and product pages. | A code PR that also touches a spec. |
| **gap report** | The list of differences between what a project's code does and what its specs and product pages say. | A review's findings. |
| **root step** | The step where the mistake behind a finding was made: spec, design, plan, tests, code or unknown. | The step that found it. |
| **question round** | Every question one step asked about one issue, counted together. | One comment or one question. |
| **page criterion** | A numbered criterion on a product page, such as `BUG-1`. | A spec's AC, which records a change. |
| **plan challenge** | The lead engineer's critical reading of a plan before the owner is asked to approve it. | The plan review, which is the owner's own. |
| **accepted risk** | A real problem in a plan that an approver chose not to have handled. Until the approver does, it is a proposed risk. | A finding that was put off, which is fixed later. |
| **harm line** | The one line that says what goes wrong for whom if a case is not handled. | The finding's evidence. |
| **part of a plan** | One thing a plan designs, such as how a PR description is read. | A file or a section of the plan. |
| **second problem** | A new plan finding in a part that already has a finding the team agreed was right. | A finding raised again after it was fixed. |
| **four points** | For one option of a choice: what you get, what it adds, what can go wrong, and when the recommendation would be wrong. | The reason for the recommendation. |
| **scoped check** | The code review and QA after a small fix: they read the fix and what it touches, and sign off again only the criteria it touches. | The full check, which reads the whole PR. |
| **carried over** | A criterion QA signed off at an earlier commit and does not sign off again, because a small fix did not touch it. | A criterion that was never signed off. |
| **owner's page** | The first part of a plan, written for the owner, of at most 400 words. | The whole plan. |
| **build sheet** | Everything in a plan after the owner's page, written for whoever builds. | Code. |
| **costly choice** | A choice that is expensive to change later, or that changes what the owner sees, risks or pays. | Any choice at all. |
| **design correction** | A comment in which the owner says how something should have been designed, in a way that also applies to later work. | A change that matters only to this ticket. |
| **design note** | A design point written for the owner to read, which nothing waits for. | A finding. |
| **rule pull request** | A small pull request that holds only an added rule. | The ticket's pull request. |
| **plan promise** | One numbered thing a plan says the build will do, change or answer. | A criterion, which the spec holds. |
| **proof table** | The last section of a spec: for each criterion, how a tester causes the case and what is then seen. | The tests themselves. |
| **self-check** | The engineer's written check of its own change before pushing it. | The lead engineer's review. |
| **run record** | The comment the harness posts after a run, with a part people see and a hidden part the harness reads. | A comment a team member writes. |
| **step result** | What a step must leave on GitHub to be ok, such as its PR or its review comment. | What the team says it did. |
| **next-step message** | The comment that says what the owner does now, when the team has stopped. | A run record. |
| **question** | Something only the owner can answer, with a plain number. | A finding, which the team acts on. |
| **angle** | One of six ways a requirement is looked at while its spec is written: who, input, state, surroundings, dependencies, consequences. | A point of view on a finding. |
| **harness labels** | The labels the harness sets, or that an approver sets to tell it something. | A project's own labels. |
| **finished PR** | A PR whose review and QA are clean, so only the merge is left. | A merged PR. |
| **put off** | The owner decided that a finding is fixed later, in an issue of its own. | A finding the team left open. |
| **test dispute** | The engineer's reasoned request to change a frozen test. | A dispute about a finding. |
| **status comment** | The one comment on an issue or PR that shows its present state and its totals line. | The next-step message, which asks the owner for something. |
| **own issue** | An issue that a terminal interview itself created. | An issue another interview, person or run opened while the interview ran. |
| **Claude sign-in** | What lets a team run use Claude: a subscription (its token, or a sign-in Claude Code saved) or an API key. | A GitHub sign-in or the agent App's key. |
| **container** | A throwaway, closed-off space on a machine in which the harness runs a project's tests. | The machine itself. |
| **image** | The ready-made set of programs a container starts from. | A picture, or a release of the harness. |
| **digest** | The exact fingerprint of one build of an image. | The version tag, which can move to a newer build. |
| **kind of test** | One of the test commands in a project's settings, such as its Python tests or its browser tests. | One test file. |
| **service** | A program that tests talk to while they run, such as a database. | A service outside the machine. |
| **early check** | The engineer's own run of the check of the new tests while the tests step is still working. | The check after the step, which decides the step's result. |
| **stand-in** | A made-up reply or part that a test puts in place of a real one. | A person who acts for the owner. |
| **ticket** | An issue together with the PRs that belong to it. An issue with no PR, or a PR that closes no issue, is a ticket on its own. | One issue's runs without those of its PRs. |
| **team message** | A comment the harness or the team posts to the owner on an issue or PR: the next-step message, the reply to a command, the queue note and the status comment. | A run record, a review report or the interview's questions. |
| **state line** | The first line of a team message: `Your turn.`, `The team is working. Do nothing.` or `Done.` | A phase of the ticket. |
| **phase list** | The lines of the status comment that show the spec, the plan, the tests and the code, each with where it stands. | The list of steps the team runs. |
| **closing line** | A line of a PR description that starts with close, fix or resolve and an issue number, alone or after a `-` or `*` list mark. A PR belongs to the lowest-numbered issue its closing lines name. | A closing word in the middle of a sentence, in an example, or on a quoted or numbered line. |
| **shared PR** | For an issue, an open PR with a closing line for it that belongs to a lower-numbered issue. | A PR that belongs to the issue. |
| **totals line** | The line on a status comment that gives a ticket's runs, time, turns and estimated cost. | The figures of one run, which its run record holds. |
| **guided setup** | The one command, `vidhi init` or `/vidhi:init`, that runs the setup steps in order. | The setup command `harness-init`, which is one part of it. |
| **setup step** | One item of the guided setup, such as a tool, a sign-in or a GitHub setting. | A team step, such as spec or plan. |
| **owner action** | A setup step only the owner can do, such as adding a secret. | |
| **starting point** | Where a project is when the guided setup starts: an empty folder, code that is not on GitHub, or a repository on GitHub. | |
| **setup pull request** | The pull request that brings the harness's files to the default branch. | A spec PR or a code PR. |
| **secret search** | The look through every commit that would become visible for keys and tokens, before anything is published. | The check on the lines a PR adds. |

## Capabilities

| Capability | What it covers |
|---|---|
| [Setting up and upgrading](adoption.md) | A project, new or existing, uses the harness without copying it, pins a version, and upgrades in one PR. |
| [Rules](rules.md) | Generic rules for each role, language and framework, which a project can replace or extend. |
| [Safety and control](safety.md) | What the team may and may not touch, who passes gates, and how the owner stays in control. |
| [Project isolation](isolation.md) | Each project keeps its own secrets, identity and data. |
| [Requirements and specs](intake-and-spec.md) | Turning a rough idea or a requirements document into issues, and an issue into approved acceptance criteria. |
| [Design](design.md) | Screens drawn and approved before building, for specs that change screens. |
| [Build, test first](build.md) | Plan, failing tests reviewed against the ACs, then code. |
| [Review, QA and findings](review-and-findings.md) | Independent review and QA, and a bounded loop for settling findings. |
| [Walkthrough and merge](merge.md) | Any change explained when the owner asks, before the owner merges. |
| [Bugs](bugs.md) | Bugs tied to the AC they break, reproduced by a failing test, then fixed. |
| [Metrics](metrics.md) | Every run measured, and a weekly file to improve the team. |
| [Knowledge base](knowledge-base.md) | A project's product and system described as they are today, kept current by every PR. |

Spec 001 AC20 to AC24 cover moving Vaikhari over and how this repository itself is run. They are
delivery commitments, not capabilities of the harness, so they stay in spec 001 only.
