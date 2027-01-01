# Changelog

One version covers the plugin, the reusable workflows and the CLI (ADR 0001 section 7). In `0.x`,
a minor bump is a breaking change. Each section says what changed and what a project must do to
upgrade; `release.yml` publishes it as the GitHub release notes.

## 0.4.0

- **Blocking findings are counted.** The status comment shows the blocking findings each review
  raised on a ticket, and the weekly file and export show them for each merged PR, with whether
  the ticket was clean. The file has new columns, so a sheet that reads it by position needs a
  look. A broken findings list no longer fails the metrics run. Nothing to do to upgrade.
- **Building follows the plan.** A build that meets a choice the plan leaves open now stops and
  asks, and can no longer change the spec or the approved plan. `/revise-plan` also works after
  the tests are written: the plan is approved again, and listed tests are written and reviewed
  again. Nothing to do to upgrade.
- **Rules for TypeScript, Vue and NestJS.** Three new generic rules say how code in these
  technologies is written, split into modules, changed with little rework, kept fast and tested,
  with principles for security, sign-in and the data layer. Each loads on its own: list `typescript`
  with `vue`, `nestjs` or both in `[rules] stack`. If your tests sit next to the code, add their
  pattern, such as `*.test.ts`, to `tests` so the test guard freezes them.
- **Guided setup.** `vidhi init` in a terminal, or `/vidhi:init` in Claude Code, walks you through
  setting a project up, and one copied line starts it on a new computer. `harness-init` and the
  steps by hand work as before. It can create the repository from an empty folder or local code,
  searches the history for secrets with Betterleaks first, and opens the setup pull request. It creates your agent App on your one click, or reuses the one
  you have, and checks it. See [docs/setup-guide.md](docs/setup-guide.md#guided-setup).
- **Questions you can answer without remembering anything.** Every numbered question from the
  spec step, the plan step and the interview now says where the ticket stands, what is
  recommended, the problem with an example, and what each choice gives and costs. The spec step
  also shows what the issue asked and what six angles led to, and asks every choice before the
  spec is opened. A session you run by hand in a project is shown the same rules.
- **A plan you can approve from one page.** A plan now starts with a page "For the owner" of at
  most 400 words, then a build sheet for whoever builds. A plan with a missing heading or a longer
  page is refused with one message. While a question of the plan step is open, no plan approval
  counts. The plan step asks costly choices before it finishes the plan and tries what is free and
  safe to try.

To upgrade a project, run `harness-move`. If the project has its own `docs/plans/_template.md`,
give it the new headings (see the plugin's `templates/plan.md`), or its next plan is refused.
Plans approved earlier stay approved.

- **Written design rules.** The layer rules now also cover one job per class and function, when a
  pattern or hierarchy is justified, repeated logic and SOLID, and Python and TypeScript with React
  have design guidance. A plan says under "Rules applied" how they shaped it. A design blocks a
  review only for a breach of a blocking rule; other design points are notes.
- **More shared rules.** Tests, refactoring, speed work, loading, record access, and a new rule for
  data and outside services, plus points for Python and for React. A React project should now list
  `typescript` next to `typescript-react` in `[rules] stack`. Some are blocking, so the next
  review of a change may name them. A project can replace or extend any of them in
  `.harness/rules/`.
- **`/add-rule`.** An approver comments `/add-rule <technology or all> <the rule>` on an issue or
  pull request, and the harness opens a small pull request that adds it as a blocking rule. Merge it
  to make it count. The team suggests the line after a design correction.
- **A technology with no rules no longer stops a step.** The rules listing, the health check and
  the plan say it has none. Check the health check's output for a misspelled name.

## 0.3.0

A trial release, like 0.2.0. Expect a 0.3.1 with fixes from real use.

### Known limits

- **The team container has not run a real step on GitHub.** Running the team's commands in a
  container (the first item under "What changed") is checked in CI with the real Claude Code, a real
  container and a stand-in model. No step has run through it with a real sign-in and model. It was
  left out for lack of time. Watch your first step on GitHub.
- **Much of the pipeline added in this version has not run for real.** The choices on a second
  problem, accepted risks and the check of a small fix on its changes only are tested in code, and
  not in a full ticket on GitHub.
- **No architecture review run by hand on GitHub has finished successfully.**
- **The API key sign-in has not been tried with a real key.**
- **No second project uses the harness yet**, so `harness-move` has not moved a real project and
  much of the GitHub side has not run in one.
- **On your own computer the team's commands do not run in a container.**
- **Windows is only partly checked.** CI runs a few tests there.
- One harness version per computer (issue #28).

### What changed

- **The owner sees what a ticket has taken** (spec 067, issue #214). The status comment on an issue
  and its PRs has one line with the number of runs, their time, turns and estimated cost.

  Upgrade: nothing to do.

- **A plan approval holds, and every plan stop has a way out** (spec 068, issue #287). You approve a
  plan again only when its text changes. Each stop before the tests names the comments that move the
  work on, `/dismiss <id>` closes a plan finding, and text below `/fix` reaches the next step. The
  tests step cannot change an approved plan.

  Upgrade: nothing to do.

- **The interview on GitHub asks its questions together** (spec 073, issue #293). One comment holds
  up to 8 numbered questions, each with a recommended answer, and you answer them in one reply, such
  as `1 yes, 2 b, 3 yes`. The interview in the terminal still asks one at a time.

  Upgrade: nothing to do.

- **Breaking: the team's commands run in a container** (spec 066, issue #221). On GitHub, every
  command a team member runs, and every program it starts, runs in a container that holds no key or
  token and reaches only the project's services and the websites the project lists. Web fetch and
  web search are refused. Without Docker or a default image a step does not start. On your own
  computer nothing changes.

  Upgrade: do this in one PR with the move, and merge it before the next step on GitHub.
  1. Name a default image in `[tests] image` that holds what every kind of test needs. A project
     that tests in two languages needs one image with both, because the team's commands run in it.
  2. List the websites the commands may reach in `[network] allowed`, such as where your packages
     come from. `harness-init` of this version suggests the package sites of your languages. Without
     a list no website is reached.
  3. Where two kinds of test give one name different fixed values, give it the same value in all of
     them, or the step stops.
  4. Run `harness-doctor`: it names what is missing.

- **A choice shows what each option costs, and a changed choice reaches the spec** (spec 076,
  issue #291). A choice of the plan step shows, for each option, what you get, what it adds, what
  can go wrong and when the recommendation would be wrong, with the lead engineer's view of each
  (one extra team run for each time choices are asked). After `/revise-plan`, or after your answer,
  the plan step says which criteria are affected and changes the spec and its product page itself;
  then you approve the spec and the plan again.

  Upgrade: nothing to change. A yes or no question looks as before.

- **On a second problem in one part of a plan, you choose** (spec 075, issue #291). The challenge
  says which part each new finding is in. On a second problem you get one question with redesign,
  drop and accept, each with what you get, what it adds, what can go wrong and when the
  recommendation would be wrong. Answer with `/run-next 1 drop`; `others first` has the other
  findings fixed first. A drop also changes the spec, which you then approve again.

  Upgrade: nothing to do. Once a PR has such a finding, an older installed harness cannot read its
  findings, so update every computer that works on the project.

- **A small fix is checked on its changes only** (spec 072, issue #296). After a fix of
  non-blocking findings, the code review and QA read the fix and what it touches. QA still runs
  every test and carries over the criteria the fix did not touch. A fix of a blocking finding keeps
  the full check, and each report says which check it was. The engineer also gets
  `harness-explanations check <pr>`, which names code with no explanation before the push.

  Upgrade: nothing to do.

- **A harmless plan problem can be accepted as a risk** (spec 071, issue #291). The engineer may
  offer a plan finding as a risk, with one line that says what goes wrong. The plan lists it, the
  lead engineer says whether that line is honest, and the harness posts the list. Your
  `/approve-plan` accepts the listed risks and `/uphold <id>` has one handled. Security findings are
  never offered, and later reviews do not raise an accepted case again. A plan changed for a finding
  also needs the engineer's self-check before the step is finished.

  Upgrade: nothing to do. Once a PR has a risk, an older installed harness cannot read its findings,
  so update every computer that works on the project.

- **Every team message says what was found and what to do** (spec 074, issue #292). Each message to
  the owner starts with `Your turn.`, `The team is working. Do nothing.` or `Done.`. A problem the
  owner must decide is explained in plain words with an example and says what `/uphold` and
  `/dismiss` each do, and no text is cut in the middle of a sentence. A stop no longer pastes the
  team's whole last answer. The status comment lists the spec, plan, tests and code, and says
  `Done.` after the merge.

  Upgrade: add the `push` trigger of `project-template/.github/workflows/vidhi-pipeline.yml` to
  the project's own `vidhi-pipeline.yml` (change `main` to the default branch), or the status
  stays on its last text after the merge.

- **A broken new test is caught in the tests step** (spec 070, issue #295). The engineer runs the
  check of the new tests itself, with `harness-new-tests check`, and fixes what it names before the
  step ends. The test review also asks whether correct code would pass each new test.

  Upgrade: nothing to do.

- **One rule for which issue a PR belongs to** (spec 069, issue #294). Every part of the harness
  now reads closing lines the same way: examples in code and comments and words in the middle of a
  sentence link nothing, and a PR that closes several issues belongs to the lowest one. Starting work
  on a higher one of them, while it has no PR of its own, stops and says what to do.

  Upgrade: a PR linked only by words in the middle of a sentence needs a line starting
  `Closes #<issue>`.

- **The team does its GitHub work through one command** (spec 066, issue #221). Steps read,
  comment, push, open pull requests and label with `harness-github`. It never pushes the default
  branch or by force, and writes no label, record or command that belongs to people or the harness.

  Upgrade: nothing to do.

- **Tests can use a database and other services** (spec 065, issue #266). A kind of test names its
  services, and the harness starts them fresh for each test file on GitHub. The team's own commands
  reach them too (see the first item).

  Upgrade: nothing to do unless your tests need a service. Then add `[[runners.services]]` (see
  the setup guide) and run `harness-init` to write its digest.

- **Any test tool, by settings** (spec 064, issue #265). Each kind of test names its test files,
  its expected failures and fixed values for its tests, so a browser testing tool needs only a
  settings change. Setup writes a Python and a TypeScript kind.

  Upgrade: nothing to do unless one of these is true. A `prefix` now means a whole folder:
  `tests/test_` no longer matches `tests/test_a.py`.
  1. A test file the harness should check is in no kind's `prefix` folder, or has another name than
     `test_*.py`, `*.test.ts` or `*.test.tsx`: change `prefix` or add `files`.
  2. A kind of test writes no JUnit report: add `junit`. The proof of a bug fix now reads the report
     too, and needs an expected failure before the fix.

- **The tests the harness runs are handed no keys** (spec 063, issue #218). The check that a new test fails
  first, and the proof of a fix, run with an empty home folder and no token or sign-in. A test file
  is stopped after 10 minutes, and all the files of one check after 25. On a computer this does not
  lock a test in: it can still read a key from the harness's own running program, or a file by its
  full path.

  **Breaking, on GitHub:** tests now run in throwaway containers with no network. A test that needs
  the network, a service that is not named in the settings, or past commits does not work there. A browser
  test works when the image holds the browser and the test starts everything it opens.

  Upgrade: name a test image, or the steps that run tests stop and `harness-doctor` fails.
  1. Run `harness-move` of this version in the project (see "One command moves a project" below).
     Its health check fails until step 2 is done.
  2. Run `harness-init` of this version. It asks for the test image and writes its digest, and asks
     for each kind of test's install command. The image must hold git, and an install command
     installs into the project folder.
  3. Merge both changes to the default branch in one PR, then run `harness-doctor`. It warns,
     without failing, about an image built more than 60 days ago.

  Upgrade: a test run in these checks is given only the basic settings a program needs to start,
  such as `PATH` and the temporary folder. Other variables are not passed on, also `CI`, `UV_*`,
  a browser path, a database address or a proxy and its certificate. The home folder is empty, so a test that reads a file there
  fails, a tool may download its cache again, and tools installed in the home folder are not found,
  such as Playwright's browsers, `pip --user` packages and pyenv.

- **Plans and walkthroughs explain the design** (spec 062, issue #251). A plan opens with the
  problem, how it works, the approaches, the choice, the design and what could break it, before any
  file list. A walkthrough explains the logic of the feature and names at most 10 files. The harness
  refuses one with a part missing or empty. A plan approved before the upgrade stays approved; a plan
  changed after it needs the new parts.

  Upgrade: if the project has its own `docs/plans/_template.md`, give it the headings from the
  harness template, or its plans are refused.

- **Every issue has the same parts** (spec 061, issue #241). Issues from the interview and from
  onboarding now have "In short", "What happens today", "Why it matters", "What should happen",
  "Done when", "Not included" and "Technical notes". The harness does not show or create a draft that
  misses one. An onboarding run can open an issue only with `harness-issue create`.
  Put-off findings (`/defer`) and raised report items (`/raise`) get the same parts: the reviewer
  writes a title and five plain sentences with each finding, and what nobody wrote says
  "Not written". When the list of findings is too big for one comment, closed findings lose them first.

  Upgrade: copy the new issue forms from the template if you want hand-written issues to offer the
  same parts. A draft shown before the upgrade may be refused at `/create`: comment to have it
  rewritten. Move every computer and workflow of a project to this version together: an older one
  cannot read a list of findings that holds the new plain words.

- **Subscription or API key** (spec 060, issue #244). A project can run on an Anthropic API key
  instead of a Claude subscription, on GitHub and on a computer, never both at once. The setup guide
  (`docs/setup-guide.md`) says how. The API key has not been tried with a real key.

  Upgrade: to use a key, copy the new workflow files from the template (they pass
  `ANTHROPIC_API_KEY` on) and set that secret in place of `CLAUDE_CODE_OAUTH_TOKEN`. A subscription
  project needs no file change. An `ANTHROPIC_API_KEY` that you keep on your computer for other
  tools now stops team runs while you are signed in with a subscription: remove it from that shell.

- **The GitHub interview keeps one issue** (spec 059, issue #215). `/create` now writes the draft
  onto the interview issue instead of opening a new one, and starts no Claude run. The weekly
  metrics now count interviews run on GitHub.
- **You see which step runs** (spec 057, issue #182). Each run of the pipeline is named after the
  issue and the step, and the issue and its PR show one "Team status" comment. A step now runs in a
  run of its own, which the comment or label run starts. To get the run names, copy the new
  `.github/workflows/vidhi-pipeline.yml` from the template; an older file still works without them.
  Run records now start with the step's plain name.
- **Saying no to the setup files still offers the GitHub settings** (spec 058, issue #201). For
  example, `harness-init` can then only create the missing labels.
- **Every finding is fixed before the merge** (spec 055, issue #175). Small findings are fixed in
  the same rounds as blocking ones, and each review and QA round says whether earlier findings are
  fixed. The team no longer puts a finding off; an approver does, with `/defer <id>`, and the harness
  opens the issue. Text below `/fix` goes to the engineer. At a round limit the message names every
  finding left.

  Upgrade: a PR with open findings can no longer be marked ready. Fix them or `/defer` them.

- **Team runs load no tool servers from the checkout.** A `.mcp.json` file in a branch could start
  a program that sees the run's secrets. Every team run now ignores such files.

  Upgrade: nothing to do, unless a team run relied on a server from `.mcp.json`; it no longer does.

- **The walkthrough is optional** (spec 054, issue #183). A PR with a clean review and QA is ready to
  merge. An approver's `/walkthrough` comment asks for an explanation of the latest commit at any
  point. `harness/walkthrough` is no longer asked for, and the old check always passes.

  Upgrade: you may remove `harness/walkthrough` from the required checks and then delete
  `.github/workflows/vidhi-walkthrough.yml`, in that order. `harness-doctor` reminds you.

- **A run record shows time, turns and estimated cost** (spec 050, issue #181). The first line of
  each record says how long the run took, its turns and its estimated cost, where they are known.

  Upgrade: nothing to do.

- **The lead engineer challenges the plan before you approve it** (spec 046, issue #184). A new
  `plan-challenge` step says how the plan can fail and whether a simpler approach exists. The engineer
  answers every finding. Each plan now numbers its promises, and each needs a planned test or a
  reason. A spec that says `Plan review: not needed` skips the challenge.

  Upgrade: a feature with an approved plan but no tests yet needs `harness-step plan-challenge <pr>`
  and a new `/approve-plan`.

- **Triage thinks before a bug is fixed** (spec 046, issue #184). The triage comment says the simplest
  fix for the whole kind of problem and how it can fail. When an approved spec or plan already
  accepted the behaviour as a risk, the owner is asked first and answers with `/run-next`.

  Upgrade: nothing to change.

- **Each criterion is proven before QA reads the spec** (spec 047, issue #184). A new spec ends with
  a proof table: per criterion, how to cause the case and what is then seen. The spec check names
  what is missing, QA checks the rows and the tests follow them. An `/approve-spec` posted before
  QA's review finished counts only when that review leaves no finding open; otherwise the harness
  says so on the PR.

  Upgrade: a spec PR that is still open needs a `## Proof` section. A project with its own
  `specs/_template.md` copies that section from `templates/spec.md`. Specs already on the default
  branch need nothing.

- **The engineer checks a change before it is reviewed** (spec 048, issue #185). A build or fix is
  finished only with a self-check on the PR: what else uses the change and, per fixed finding, the
  other forms tried. QA now waits until the review has nothing open, small findings included. Each
  finding names the earliest step that could have prevented it, with the line of the spec or plan.

  Upgrade: nothing to change. Review and QA findings are no longer fixed in one round, so the limit
  of two fix rounds can be reached sooner; `/fix` allows one more.

- **The harness does the paperwork** (spec 049, issue #185). It shows the latest failing output of the
  new tests in one comment, names Python code with no docstring before a reviewer sees it, and marks
  the product page rows of a finished feature or bug fix as built, with no Claude run.

  Upgrade: the agent App needs write access to the repository's contents, as the setup guide already
  asks. In an older project the first change to a Python file means explaining every function in it.
  A PR whose tests were frozen before the upgrade may need `/allow-test-change` for that.

- **A step says ok only when its result is on GitHub** (spec 051, issue #193). When the PR, the review
  or another result is missing, or a review names more findings than it recorded, the run counts as
  failed and nothing carries on. One comment says what is missing, what the team said last, where
  pushed work is and how to carry on. Text in single quotes, or in a heredoc whose marker is in
  quotes, now goes through the guard whatever it holds, and more ways to hide a blocked command are
  closed.

  Upgrade: nothing to change.

- **Setup creates the labels the harness uses** (spec 052, issue #169). `harness-init` shows the
  missing ones as one change and creates them when you say yes; `harness-doctor --github` fails while
  one is missing. A step in which the harness's guard did not start now counts as failed and says so,
  and a guard installed from older files of the same version is installed again.

  Upgrade: run `harness-init` of the new version once in each project, choose the GitHub settings, and
  say yes to the change named `labels`.

- **The owner is told what to do next** (spec 053, issue #170). When the team stops, one comment
  that starts "What you do now" lists each action with the exact comment to write. A step on your
  computer posts and prints it too. QA's findings now start with `S` on a spec and `D` on the code.
  An accepted spec finding goes back to the product owner once, and after that you can `/dismiss`
  it. `/run-next` and `/revise-plan` take answers on the same line.
  The team's questions are numbered, each with a recommended answer, and only the unanswered ones
  are asked again.

  Upgrade: nothing to change. Findings with a `Q` id still work.

- **Small stops settle themselves** (spec 056, issue #200). A spec approval stands until the text of a
  criterion changes; then you see the old and the new text and approve again. A QA round that only
  checks answers to small spec findings does not use up the rounds. A finding that only you can
  decide comes to you at once, with `/dismiss` to let the change stand and `/uphold` to have it
  undone. Only code you added or changed needs an explanation, and a missing one sends the engineer
  back once before you are asked. A test dispute names each test and the change, and your
  `/allow-test-change` covers only those files and carries on by itself; `/allow-test-change all`
  covers every frozen test. Test files taken over from the default branch no longer fail the test
  guard. A PR that conflicts with the default branch is brought up to date by a new `update` step
  before the code review.

  Upgrade: nothing to change. An approval on an open PR is noted for the spec as it is at the next step.

- **Carry on the GitHub pipeline with `/run-next`** (spec 045, issue #177). After answering the
  team's questions or blocking a finding, comment `/run-next` on the issue or PR; answers go on
  the lines below it. vidhi-ai now runs its own pipeline from its default branch.
- **The issue interview counts its tokens only on the issues it created** (spec 044, issue #164).
- **The owner reviews the plan before the tests are written** (spec 012, issue #38). A new
  `plan` step writes the implementation plan and stops. Ask questions on the PR, run the step
  again, and comment `/approve-plan`. The review then checks the code against the plan. A spec
  that says `Plan review: not needed` gets a plan but no stop.

  Upgrade: a feature that has an approved spec but no tests yet needs `harness-step plan <pr>` and
  an approval before `harness-step tests <pr>`.

- **The issue interview in the terminal counts its tokens and cost** (spec 042, issue #143). The
  numbers are Claude Code's own telemetry, received on your computer only, and the weekly metrics
  add them to the PR that closes the issue.

  Upgrade: nothing to change.

- **The terminal interview counts only its own issues** (spec 044, issue #164). Run records, tokens
  and cost go only on the issues that interview created, never on one another run opened at the
  same time. When it cannot tell which issues are its own, it says so in the terminal. The
  interview now creates issues with `harness-issue create`.

  Upgrade: nothing to change.

- **Every step run on your computer loads the plugin from `VIDHI_PLUGIN_DIR`** when it is set.
  Before, only some did, so steps could not start in a vidhi-ai checkout.

  Upgrade: nothing to change.

- **A run record no longer names folders on your computer.** The command it shows keeps only the
  last part of each file or folder. Before, it showed full paths, which can hold your user name.

  Upgrade: nothing to change. Records already posted keep their paths; delete any you do not want
  seen.

- **A comment revises the plan** (spec 043). With the pipeline on, write `/revise-plan` with your
  questions below it. The engineer answers, revises the plan and stops again.

  Upgrade: nothing to change.

- **One command moves a project to another version** (spec 013, issue #40). `harness-move` shows
  every place that names the version and what the release notes ask, writes them all on your yes
  and runs the health check. It also goes back to an older version
  (`harness-move 0.2.0`). The health check's message about versions that disagree names it.

  Upgrade: to move a project to this version, run
  `uvx --from git+https://github.com/rsoman/vidhi-ai@v0.3.0 harness-move` in it instead of editing
  the version pins by hand. From now on, upgrade every project this way.

- **A renamed approvers variable works on GitHub** (issue #73). The workflows send the approvers
  as `HARNESS_OWNER`. The metrics, export, test guard, criteria coverage and walkthrough commands
  now copy them under the project's `owner_variable`, as review and pipeline already did.

  Upgrade: nothing to change.

- **The metrics count the questions asked before building** (spec 039, issue #135). The issue step
  and the spec step each leave a hidden line on the issue with how many questions they asked, all
  rounds of one step added together. The weekly metrics file gets `questions_issue` and
  `questions_spec` next to the fix rounds, empty when no count was recorded, and the export has one
  `questions` line per issue and step. A requirement split into several issues counts the
  interview's questions once, on the first issue.

  Upgrade: nothing to change. Issues from before this show an empty count.

- **Each finding names the step that caused it** (spec 038, issue #134). The reviewer, test
  reviewer, bug check and QA now name the root step of every finding: spec, design, plan, tests,
  code or unknown. You correct one with `/root R3 plan` on the PR (approvers only, like `/uphold`).
  The weekly metrics file gets six columns, `findings_root_spec` to `findings_root_unknown`, that
  leave out dismissed findings, and the export says who set each step.

  Upgrade: nothing to change. Findings saved before this read as unknown.

- **QA reviews each spec before you approve it** (spec 037, issue #97). A PR that only changes
  specs and product pages now gets QA's spec review on its own, even as a draft, in place of the
  lead engineer's review. QA checks the spec against every other spec and product page, its size
  and each criterion, and reports findings you rule on as usual. The product owner answers each
  finding (new step `spec-answer`) by changing the spec or rejecting it with evidence. A spec
  approval does not count while a blocking finding is open. The spec check also warns, without
  failing, about more than 12 criteria and about fast, clear, easy or properly with no number.

  Upgrade: nothing to change. Not yet run on a real spec PR on GitHub.

- **Describe a project that already has code** (specs 036, 040, 041, issue #96). The new step
  `harness-step onboard [area]` checks what one area of the code really does against the specs and
  product pages: the engineer reads and runs the code (only the commands you agree to), the product
  owner reads what is written, and you settle each gap in an interview. The result is one PR of
  product pages whose rows are page criteria marked existing behaviour. On GitHub, the `onboarding`
  label on an issue starts the same step by comments (no command approval, none of the project's
  secrets). A bug can now be tied to a page criterion as well as to a spec AC
  (`harness-page-criteria find <id> --base <branch>`), so bugs in code that was built before the
  project had specs go through the bug step. After review and QA of such a bug fix, a new
  product-owner step, `page-status`, marks the page criterion `built`. `harness-init` names the step
  when it finds code.

  Upgrade: nothing to change. The pipeline file already receives the label and comment events.

- **Breaking: the project names its own required checks** (spec 035, issue #105). The harness does
  not run the project's full test suite, so a project could merge a PR that breaks its tests. The
  settings now have `required_checks` under `[project]`, and `harness-doctor --github` fails while
  it is empty or while a listed check is not required on the default branch. `harness-init` asks
  for the names (`--checks`) and requires them together with the harness's own.

  Upgrade: add `required_checks = ["<the check that runs your tests>"]` under `[project]` in
  `.harness/project.toml`, require that check in the default branch's ruleset (run `harness-init`
  again, or see step 6 of `docs/setup-guide.md`), then run `harness-doctor --github`.

## 0.2.0

The first version whose GitHub workflows (review, pipeline, interview, metrics, architecture
review) a project can call. Treat it as a trial: every part is unit tested, but apart from the
architecture review on vidhi-ai itself, none of these workflows has run in a project yet, and the
first project's setup is where they get their first real run. Expect a 0.2.1 with fixes from it.

### Known limits

- **The architecture review has not published a complete report on GitHub yet.** On vidhi-ai
  (report issue 128) the whole chain worked: 15 helpers read all 208 files and the lead posted a
  report, at about $4.50 and 21 minutes on Sonnet. The harness refused that report for a long
  verdict; that refusal is now a note (spec 032), but no run has been made since.
- **A public repository must allow `pull_request_target` for automatic review.** Since 2
  December 2026 GitHub blocks it unless an Actions policy allows the caller, so automatic review
  does not start until the owner adds the policy in step 6 of the setup guide (ADR 0008, 0009).
  `harness-doctor --github` does not check the policy.
- **Not yet seen on GitHub:** the `/allow-test-change` re-run through the workflow token, the
  issue interview by comments, the required check name `test-guard / test-guard`, and Claude Code's
  plugin install prompt in a project.
- **The project's own test suite is not a required check** unless the owner adds it to the ruleset
  (issue #105).
- One harness version per computer (issue #28).

### What changed

- **The architecture review runs only when you start it** (spec 033): the reminder after every
  10th merged PR and on a `release` label is gone, so nothing runs on every merge. `/raise` stays.
  The architecture caller no longer listens to pull request events, so a public repository's
  Actions policy needs only `vidhi-review.yml` (ADR 0009). An old `remind_after` setting is
  ignored; `harness-doctor` names it so you can delete it.
- **A refused architecture report stays readable** (spec 032, issue #129): when the harness refuses
  a posted report, the closed issue now shows it under a heading saying it was refused, instead of
  throwing it away. A verdict longer than asked is a note, not a refusal.
- **Run records cover the whole run** (spec 032): a run that waits for background work, such as
  the review's helpers, records its time from start to end and counts every turn. Before, it
  recorded only the last few seconds.
- **The architecture review reads every file** (spec 031, issue #125): the lead engineer splits the
  source files into groups and hands each to a reading helper, which reads every file in its group
  and returns notes with evidence. The first run on GitHub read 6 of 205 files. A run now costs
  more and takes longer, in line with the number of files.
- **The architecture report names what was read** (spec 030, issue #124): Coverage lists the files
  read, or says all, and the harness lists the files not read itself. A Mixed value other than yes
  or no is refused with the part and the value named, and a refused report lists its problems one
  per line.
- **The guard reads heredoc text as text** (spec 029, issue #123): text handed to a command with
  `<<'EOF'` is no longer read as commands, so a report with an apostrophe goes through. It is still
  searched for secrets and `$(`; a shell or interpreter fed a heredoc, and a heredoc with no end
  line, are blocked.
- **Team runs can use their tools** (spec 028, issue #119): Claude Code refused every command in a
  team run, because nobody was there to approve it, so no team step could work. Now the guard
  approves every call it allows in a team run, and blocks the rest as before. Claude Code also
  refuses a base list in every team run, whatever the guard says: `curl`, `wget`, `nc`, `ssh`,
  `scp`, `sudo`, `su`, and changes to `.harness/`, `.github/`, `.claude/`, `CLAUDE.md` and `.env`
  files. The owner's own sessions are unchanged.
- **Simpler code, fewer comments** (owner's rule): the readable-code rule the team follows now asks
  for simple code, one plain flow per function, simple names and a short plain-word docstring, with
  comments only where a line is not obvious. Long step-by-step docstrings are no longer required.
- **No team run without the harness's plugin, and an unfinished run says why** (spec 027, issue
  #113): every team step first asks Claude Code whether the vidhi plugin loads in the run. If not,
  the step stops before the team does any work, says what to do, and leaves a failed run record;
  before, a local run on a computer without the plugin ran with no rules and no guard. A run that
  does not finish now shows the team's last message, masked and cut to 2,000 characters before it
  is written anywhere. Each step takes about 2 seconds longer for the check, with no Claude usage.
  A project needs to do nothing beyond the version.
- **Public repositories and `pull_request_target`** (ADR 0008): the setup guide has a step for
  the Actions policy, and the product and system pages say which criteria are built.
- **The issue interview also runs on GitHub, by comments** (spec 026, issue #94): put the
  `interview` label on an issue whose title or body is the rough line, and the product owner asks
  one question per comment, each after an approver's answer, until it shows the decisions and the
  draft. An approver's `/create` after the draft creates the issue under the agent App, links it
  and closes the interview issue; a `/create` before the draft gets a reply and creates nothing.
  A body starting with `--short` asks for the short Q&A. Only approvers' labels and comments start
  runs; closing the issue or taking the label off stops it; runs on one issue take turns; nothing
  runs while the pipeline is off. Each run is a team step with a run record, and costs one Claude
  run. A project needs no new file: `vidhi-pipeline.yml` already sends these events, and it only
  needs the pipeline switched on.
- **The issue interview runs in the owner's terminal** (spec 025, issue #94): `/vidhi:issue`
  could not run, because it needs the owner's answers and the step runner ran Claude headless on
  a number. Now `harness-step issue "<rough line>"` (or `harness-step issue --short "<rough
  line>"`) opens Claude Code in the owner's terminal as the product owner, with its rules and the
  guard, and the issue is created under the agent App on the owner's yes. With no line, no
  terminal, inside a GitHub workflow, or with a settings or agent App problem, it names every
  problem and does not start. Every other step runs by number as before. A project needs to do
  nothing.
- **An approver's allow comment runs the test guard again at once** (spec 024, issue #93):
  `/allow-test-change` or `/allow-protected-change` from an approver on an open PR now re-runs the
  test guard on the PR's latest commit, so its check turns green without a push. The re-run comes
  from the pipeline file `vidhi-pipeline.yml`, with the pipeline switched on or off, and runs no
  Claude. When it cannot run (no guard run on the latest commit, a run still going, or GitHub
  refuses), one PR comment says so and what to do. `harness-doctor` now names a missing
  `vidhi-pipeline.yml`.
- **A second round of bug-check findings goes to triage** (spec 023, issue #92): on a bug's PR,
  findings from any bug check are now triaged by the pipeline on its own, as after a test review.
  Before, the second round was taken as already triaged and the pipeline stopped at a gate with
  nothing for the owner to decide. A project needs to do nothing.
- **The owner's rulings survive a review that does not finish** (spec 022, issue #91): a
  `/uphold`, `/dismiss` or `block` waiting when the review on GitHub starts is applied before the
  review saves the findings record it puts back after a time limit, turn cap or error, so the
  decision and its reply now stay. Only the unfinished run's own findings are left out, as before.
  A ruling posted once the review has started waits for the next step. A project needs to do
  nothing.
- **Text in any language works on Windows** (spec 021, issue #90): what Claude Code, gh, uv and
  the project's own commands print is read as UTF-8 on every platform, not with the Windows code
  page, so Hindi, emoji or an accented name no longer garbles a comment or crashes a step. A byte
  that is not valid UTF-8 shows as a replacement mark. A project needs to do nothing.
- **The tool guard reads every way a shell or interpreter is started** (spec 020, issue #89):
  `bash -lc`, `sh -ec`, `bash --login -c`, `python3.12 -c`, a full path or `.exe`, PowerShell
  (`pwsh -Command`) and the command prompt (`cmd /c`) are checked like the plain `-c` form.
  Code the guard cannot read is blocked with a reason that asks for the command written plainly:
  PowerShell's encoded command, code piped into a shell (`echo ... | bash`) and a shell started
  by `xargs`. A project needs to do nothing. An agent that used one of these forms for harmless
  work still can, except piping text into a shell, which it now writes as `bash -c`.
- **Spec check** (spec 017, issue #83): the command `harness-spec-check` finds format problems in a
  spec before the owner approves it (missing sections, badly numbered or badly formed criteria, a
  criterion with no source, no plan-review line, open decisions, em dashes), all at once with the
  line and the fix. The product owner runs it before opening a spec PR, and `test-guard.yml` runs
  it on every PR; an older spec a PR edits fails only for problems the PR brings in. The product
  owner also writes criteria that read one way and splits large or mixed requirements (specs 018,
  019). A project needs to do nothing: the test guard it already calls runs the check.
- **Architecture review of the whole codebase** (spec 014, issue #47): a new step
  `architecture-review`, a new reusable `architecture.yml` with its caller
  `vidhi-architecture.yml`, and the command `harness-architecture-review`. An approver starts it from
  the Actions tab whenever they want one (spec 033 removed the reminder); the report is an issue,
  and findings become issues with `/raise A2`. New optional setting
  `[architecture-review]` (`page`). It can also be started from your own computer with `harness-architecture-review start`. To upgrade and use it: add
  `.github/workflows/vidhi-architecture.yml`; nothing else is needed.
- **The architecture review runs on vidhi-ai itself**: vidhi-ai has its own `.harness/project.toml`
  and caller workflow, and `architecture.yml` has a new optional input `vidhi_ref`. A project
  needs to do nothing; leave the input out.
- **The architecture review on vidhi-ai itself no longer asks for a plugin pin**: the doctor
  skips that one check when the project's repository is `rsoman/vidhi-ai`. To upgrade, nothing is
  needed.
- **Agent App permissions**: the architecture review asks the agent App for Checks: read and
  Actions: read. To upgrade, add both to the App (Settings > Developer settings > GitHub Apps) and
  accept the update on each installation.
- **Accented file names on Windows** (issue #75): git output is read as UTF-8 on every computer,
  so the test guard no longer crashes on such names, and the red check finds them. A change to
  only the line endings of a frozen test is now reported. To upgrade, nothing is needed.
- **A step that reproduces a bug** (spec 002, issue #20): `harness-step bug-repro <issue>` writes
  the failing test and opens the bug's PR, after `bug` has finished. To upgrade, nothing is needed.
- **The pipeline runs on GitHub** (spec 011, issue #20): a new reusable `step.yml` and its caller
  `vidhi-pipeline.yml`. An approver's `ready` label and gate comments run the team's steps, one
  per run and one feature at a time, up to the next gate. It is off until the variable
  `VIDHI_PIPELINE` is `on`. To upgrade and use it: add `.github/workflows/vidhi-pipeline.yml`,
  set the variables and secrets the review already uses, then set `VIDHI_PIPELINE`.
- **Options for the weekly metrics run** (spec 010, issue #21): `harness-metrics` takes `--since`,
  `--export`, `--publish BRANCH` and `--summary FILE`. Without options it behaves as before. The
  GitHub workflow below uses them. To upgrade, nothing is needed.
- **Weekly metrics on GitHub** (spec 010, ADR 0007, issue #21): a new reusable `metrics.yml` and
  its caller `vidhi-metrics.yml` keep `prs.csv` and `export.jsonl` on the branch `vidhi-metrics`
  every week. `harness-init` offers the branch's ruleset and the environment, and
  `harness-doctor --github` checks them in a project that has the caller. To upgrade and use it:
  add `.github/workflows/vidhi-metrics.yml`, run `harness-init` for the ruleset and environment,
  and add the deploy key and its `VIDHI_METRICS_KEY` secret as `docs/setup-guide.md` says.
- **Design after approval, then a design gate** (spec 009, issues #23 and #17):
  `harness-step design` refuses until an approver has commented `/approve-spec` and the spec PR
  carries the `screens` label applied by an approver. A new optional `[design] system` setting names
  the files or folders that hold the design system; the designer reads them and the existing
  screens, uses only what they hold, and with none proposes a minimal one for approval. On a spec
  with screens, `harness-step tests` now also refuses until an approver has commented
  `/approve-design` after the latest design, and posts a `Design approved` comment linking the
  approved version. If someone who is not an approver removes or re-applies an approver's `screens`
  label, both steps refuse. To upgrade, nothing is needed: specs without the label behave as
  before. Add `[design]` to use a design system.
- **Model per step** (spec 008, issue #27): an optional `[models]` table in
  `.harness/project.toml` names a model for some steps, for example `review = "opus"`; every
  other step runs on `[project] model` as before. Every subagent of the step runs on the same
  model. An unknown step or an empty model stops every command and `harness-doctor` names it; a
  model Claude Code refuses fails the step, naming the step, the model and the setting. Run
  records add `model` and `model_from` (`step` or `project`). A Claude result marked as an error
  is now recorded as `error` even when Claude Code calls it a success.
- **Exclusion flag** (spec 016, issue #25): the coverage list marks an exclusion (`Not testable by a
  scenario: <reason>`) that is new in the PR, or whose reason changed, compared with the spec on
  the base branch, and shows the old reason. It informs the owner and never fails the check.
- **AC coverage check** (spec 007, issue #25): a new command `harness-ac-coverage` proves that
  every acceptance criterion of the spec a PR delivers has a scenario tagged with it, and that no
  scenario carries a criterion tag the spec does not have. `harness-step tests` runs it before the
  red check and posts the coverage list on the PR; `test-guard.yml` runs it on every push once the
  tests step has run. It proves only that a tag exists; the test review still judges whether each
  scenario tests its criterion. A criterion that only review can check can say
  `Not testable by a scenario: <reason>` in the spec and is then listed as excluded.
- **Requirement interview and cross-spec check** (spec 005, issue #22): `/vidhi:issue` now
  interviews the owner one question at a time until nothing is open, and records each decision in
  the issue; `/vidhi:issue --short` keeps the old few-at-a-time Q&A. `/vidhi:spec` first checks the
  requirement against every spec and product page and asks about overlaps, contradictions, blind
  spots and up to three enhancements in one round; the spec PR shows what was compared and found.
  A project already set up can copy the two new optional fields (`decisions`, `open_decisions`)
  from the template's issue forms; without them the same lists go in the issue body.
- **`harness-init`**, the setup command (spec 003): run from the project folder with
  `uvx --from git+https://github.com/rsoman/vidhi-ai@vX.Y.Z harness-init`. It suggests the
  settings, shows every file before writing, merges into an existing `.claude/settings.json`,
  never overwrites, runs the health check, and can apply the GitHub settings through `gh` after
  asking each time (ADR 0004).
- **`harness-doctor --github`** also checks the project's GitHub variables, secrets by name, the
  default branch's ruleset, the required checks and the agent App.
- **Setup guide**, [`docs/setup-guide.md`](docs/setup-guide.md): from no harness files to a first
  team run. It sets up a short `vidhi` command (a shell function over `uvx`) with the computer's
  version in the user variable `VIDHI_VERSION`.
- **Independent review on GitHub** (spec 004, ADR 0005): the reusable `review.yml` and the
  project's caller `vidhi-review.yml`. A PR is reviewed when it is opened ready for review, when a
  draft is marked ready, when a person adds the `re-review` label, or by hand from the Actions
  tab. The repository variable `VIDHI_AUTO_REVIEW=off` switches automatic review off. Forks get a
  note instead. Run records say when a run was on GitHub; transcripts are kept for 90 days in
  private repositories only.

- **Rulings by comment** (spec 006): an approver settles a disputed finding with `/uphold R3` or
  `/dismiss R3 R5: reason` on the PR. The next step applies every waiting ruling before its gates
  and replies on the PR; the latest ruling on a finding wins. `fix` waits until no dispute is open,
  so upheld findings are fixed in one round. `ai:disputed` now follows the ledger.
- **`harness-ledger ready <pr> [--label]`** marks a PR ready, and adds `ai:ready-to-merge` with
  `--label`, only while no dispute is open. The guard blocks every role from `gh pr ready` and
  from adding `ai:ready-to-merge` directly.

### Upgrade

Move every place that names the version from 0.1.0 to 0.2.0 in one PR: `vidhi_version` in
`.harness/project.toml`, the plugin ref in `.claude/settings.json` and the `@v0.1.0` of each caller
workflow (`harness-doctor` names any place you missed). Then move every other project on the same
computer too (one version per computer).

The agent App needs Checks: read and Actions: read for the architecture review (accept the update
on each installation). In a public repository, add the Actions policy from step 6 of the setup
guide, or automatic review never starts.

To get reviews on GitHub, a project already set up adds the caller file
`.github/workflows/vidhi-review.yml` (from `project-template/` at this version), the repository
variable for the agent App's ID and the two secrets the review reads, as listed in step 6 of
[`docs/setup-guide.md`](docs/setup-guide.md). Without them nothing changes for the project.

A project that already has `.github/workflows/vidhi-architecture.yml` copies it again from
`project-template/`: the new one has no `pull_request_target` trigger, because the reminder is gone.
Delete `remind_after` from `[architecture-review]` in `.harness/project.toml` if it is there.

Scenarios now say which spec they belong to: tag the `Feature:` line (or each scenario) with
`@spec-NNN`, the spec's number, next to the existing `@ACn` tags. A scenario with no spec tag counts
for no spec, so a spec built before this release shows every criterion as uncovered when it is
checked.

A project already set up can also copy the two new optional issue-form fields (`decisions`,
`open_decisions`) from `feature.yml` and `bug.yml` in `project-template/.github/ISSUE_TEMPLATE/`.
Its old forms keep working without them.

To set up a new project, follow the guide.

The allow comments re-run the test guard through `vidhi-pipeline.yml`: a project that has not
copied that file (from `project-template/` at this version) adds it, even if it keeps the pipeline
switched off, or the health check (and so the test guard) names it as missing. The file needs the
repository variables and the secret it already lists. No change to `vidhi-test-guard.yml`
beyond the version.

Nothing to do for the model per step: without `[models]` every step runs as before. To use it,
copy the commented `[models]` example from `project-template/.harness/project.toml`. Team runs need
Claude Code 2.1.257 or later for every subagent to follow the step's model.

## 0.1.0

The first release: the harness v1 from Vaikhari, carried into its own repository (spec 001,
ADR 0001 section 9, port PRs 2 to 8).

### What it contains

- **Plugin `vidhi`**: five agents (product owner, designer, engineer, lead engineer, QA), one
  `/vidhi:<step>` skill per team step plus `/vidhi:run`, and hooks: the guard before every tool
  call, a refusal for team steps started without a role, and the always-on rules in agent runs.
  The hooks run through a launcher that the first session installs into the plugin's data folder.
- **Generic rules**: always-on, core (writing, readable code, code style, testing, review,
  delivery, decision records, security), one per role, and stack rules for Python and for
  TypeScript with React. A project replaces or extends any of them in `.harness/rules/`.
- **CLI**: `harness-hook`, `harness-rules`, `harness-step`, `harness-ledger`,
  `harness-test-guard`, `harness-secret-scan`, `harness-walkthrough-check`, `harness-metrics`,
  `harness-export` and `harness-doctor`.
- **Reusable workflows**: `test-guard.yml` (harness doctor, secret scan, frozen tests and
  protected paths) and `walkthrough.yml` (the `harness/walkthrough` status).
- **Gates**: only approvers named in the project's variable pass them, and never through a
  comment Claude posted.
- **Project template** and document templates (spec, plan, ADR, walkthrough).

### Upgrade

There is nothing to upgrade from. To set the harness up in a project, follow the setup guide,
[`docs/setup-guide.md`](docs/setup-guide.md), read at the tag you set up. (These notes first listed
the steps here and asked for the agent App's key as a GitHub secret; no workflow of this version
needs it, and the key stays on the owner's computer. The guide replaces that list.)
