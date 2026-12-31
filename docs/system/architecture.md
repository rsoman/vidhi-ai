# Architecture

How vidhi-ai is put together today, and how a project uses it. Engineer voice. The reasons are in
ADR 0001 (packaging) and ADR 0002 (the team); this page is the current state. How the parts behave
step by step is in [technical-design.md](technical-design.md).

Status: partly built. Each section moves to `built` in the PR that delivers it.

## Context

```mermaid
flowchart LR
  owner[Owner and approvers] -->|issues, gate comments, merge| gh[GitHub: the project repository]
  owner -->|runs steps by hand| cc[Claude Code with the vidhi plugin]
  cc -->|posts, pushes as the agent App| gh
  gh -->|PR events: review now, pipeline v1.1| wf[Project workflow callers]
  wf -->|uses @vX.Y.Z| rw[vidhi-ai reusable workflows]
  rw -->|harness-step| cc
  cc -->|model calls| claude[Claude, on the owner's subscription]
```

- People: the owner (and, later, other approvers the project names) write issues, pass gates and
  merge. Everything else is done by the team of role agents.
- Claude Code is the runtime for every agent, local or in Actions; the model runs on the project
  owner's Claude subscription token. No other agent framework.
- GitHub is the only shared state: issues, PRs, comments, labels and commits. Agents hand off
  through these, never by talking to each other.

## Parts

One repository, released under one tag `vX.Y.Z`, holds four parts:

| Part | Where | Delivered to a project by | Status |
|---|---|---|---|
| Claude Code plugin: agents, skills (`/vidhi:<step>`), hooks | `agents/`, `skills/`, `hooks/`, `.claude-plugin/` | marketplace `vidhi` pinned in the project's `.claude/settings.json` | built (port PR 7); not yet run in a project |
| Python CLI: `harness-hook`, `harness-test-guard`, `harness-rules` | `src/vidhi/` | hooks: the launcher venv in the plugin's data folder (SessionStart installs it); skills and the owner: `uvx --from` the plugin folder; the pinned checkout in Actions | built (port PR 2); hook events and launcher (port PR 7) |
| Python CLI: `harness-step`, `harness-ledger`, `harness-secret-scan` | `src/vidhi/` | as above | built (port PR 4); called by the skills (port PR 7) |
| Python CLI: `harness-metrics`, `harness-export` | `src/vidhi/` | as above | built (port PR 5); one command writes both and publishes them to a branch (spec 010: `vidhi.services.metrics_weekly`, `vidhi.adapters.git_branch`); run weekly by `metrics.yml` |
| Python CLI: `harness-walkthrough-check`; agent App token minting (`vidhi.adapters.app_token`) | `src/vidhi/` | as above | built (port PR 6) |
| Python CLI: `harness-move`, moves a project to another version (`vidhi.cli.move`, `vidhi.services.move`) | `src/vidhi/` | `uvx --from git+https://github.com/rsoman/vidhi-ai@vX.Y.Z harness-move` in the project folder; reads the releases through `gh` | built (spec 013); not yet run in a project |
| Python CLI: `harness-doctor` | `src/vidhi/` | as above; run by `test-guard.yml` | built (port PR 7); `--github` (spec 003) |
| Python CLI: `harness-init`, the setup command (`vidhi.cli.setup`, `vidhi.services.setup_files`, `vidhi.services.github_settings`, `vidhi.adapters.github_cli`) | `src/vidhi/` | `uvx --from git+https://github.com/rsoman/vidhi-ai@vX.Y.Z` in the project folder, before the plugin is installed; the wheel bundles `project-template/` as `vidhi/_template` | built (spec 003) |
| Python CLI: `vidhi init`, the guided setup (`vidhi.cli.guided_setup`, `vidhi.services.guided_setup`, `vidhi.core.guided_setup`, `vidhi.adapters.computer`), also `/vidhi:init` (`skills/init`) | `src/vidhi/`, `install.sh`, `install.ps1` | one copied line installs `uv` and starts it from the release's archive, so Git is not needed; in Claude Code the skill runs it once per step (`--chat`) | built (spec 077) |
| Python CLI: `harness-github`, the team's GitHub work: read, search, comment, push, open a draft pull request and label, with only what a step needs (`vidhi.cli.github`, `vidhi.services.team_github`, `vidhi.core.team_github`) | `src/vidhi/` | every skill that works on GitHub | built (spec 066) |
| Python CLI: `vidhi.cli.box_client`, stands in inside the team's container for the commands that need GitHub or run the tests: it sends the command, its input and the new commits to the proxy, and the harness runs it outside (`vidhi.services.box_commands`, rules in `vidhi.core.box_commands`) | `src/vidhi/` | the container | built (spec 066) |
| Python CLI: `vidhi.cli.box_uvx`, stands in for `uvx` inside the team's container: runs a harness command there, or sends it outside when it needs GitHub | `src/vidhi/` | the container | built (spec 066) |
| Python CLI: `vidhi.cli.box_shell`, the wrapper Claude Code starts for each shell command of a step with a container | `src/vidhi/` | Claude Code outside the container, on GitHub | built (plan 066) |
| Python CLI: `harness-ac-coverage` (`vidhi.cli.ac_coverage`, `vidhi.services.ac_coverage`, `vidhi.core.ac_coverage`, `vidhi.core.feature_tags`) | `src/vidhi/` | as above; run by `test-guard.yml` and by `harness-step` after a tests step | built (spec 007) |
| Python CLI: `harness-spec-check` (`vidhi.cli.spec_check`, `vidhi.services.spec_check`, `vidhi.core.spec_check`) | `src/vidhi/` | as above; run by `test-guard.yml` on every PR and by the product owner before a spec PR | built (spec 017) |
| Python CLI: `harness-issue`, creates the team's issues after checking their parts, and notes the terminal interview's (`vidhi.cli.issue`, `vidhi.services.create_issue`, `vidhi.adapters.issue_account`, `vidhi.core.issue_account`) | `src/vidhi/` | called by the issue skill in a terminal interview | built (spec 044) |
| Reusable workflows: `test-guard`, `walkthrough` | `.github/workflows/` | `uses: rsoman/vidhi-ai/.github/workflows/<x>.yml@vX.Y.Z` from thin callers | built (port PRs 4 and 6) |
| Reusable workflow `review` and `harness-review` (`vidhi.cli.review`, `vidhi.services.review`) | `.github/workflows/review.yml`, `src/vidhi/cli/review.py`, `src/vidhi/services/review.py` | the caller `vidhi-review.yml` on `pull_request_target` and by hand (ADR 0005) | built (spec 004); not yet run in a project |
| Reusable workflow `metrics` | `.github/workflows/metrics.yml` | the caller `vidhi-metrics.yml` weekly and by hand (ADR 0007) | built (spec 010); not yet run in a project |
| Reusable workflow `step` and `harness-pipeline` (`vidhi.cli.pipeline`, `vidhi.services.pipeline`, `vidhi.services.interview`, `vidhi.services.interview_create`, `vidhi.services.interview_failed`, `vidhi.core.interview`, `vidhi.core.interview_draft`, `vidhi.services.onboarding`, `vidhi.core.onboarding`, `vidhi.services.pipeline_run`, `vidhi.services.pipeline_plan`, `vidhi.core.pipeline`, `vidhi.adapters.github_pipeline`, `vidhi.adapters.github_issues`) | `.github/workflows/step.yml`, `src/vidhi/` | the caller `vidhi-pipeline.yml` on an issue label, a comment and by dispatch; its `rerun-guard` job runs `harness-test-guard rerun` on an approver's allow comment; its `interview` job runs `harness-pipeline interview` on an interview issue's label and comments; its `onboarding` job runs `harness-pipeline onboard` on an onboarding issue's label and comments | built (spec 011, spec 024, spec 026, spec 040); not yet run in a project |
| Reusable workflow `architecture` and `harness-architecture-review` (`vidhi.cli.architecture_review`, `vidhi.services.architecture_review`, `architecture_raise`, `architecture_settings` (names missing variables and secrets), `vidhi.core.architecture_review`, `architecture_report`, `architecture_settings`, `vidhi.adapters.github_architecture`) | `.github/workflows/architecture.yml`, `src/vidhi/` | the caller `vidhi-architecture.yml` by hand and on an approver's `/raise` comment | built (spec 014); not yet run in a project |
| Release: `vidhi.release` (version stamps, bump, notes) and `release.yml` | `src/vidhi/release.py`, `.github/workflows/release.yml`, `CHANGELOG.md` | vidhi-ai's own; tags `vX.Y.Z` when a new version reaches `main` | built (port PR 8) |
| Rule resolution (`vidhi.core.rules`) | `src/vidhi/core/rules.py` | `harness-rules show <role>` | built (port PR 2) |
| Generic rule files: always-on, core, per role, per stack entry (language or framework) | `rules/` (also bundled in the package as `vidhi/_rules`) | resolved with the project's `.harness/rules/` | built (port PR 7) |
| Project template and document templates | `project-template/`, `templates/` | written into a project by `harness-init` (spec 003) | built (port PR 7) |

The repository root is both the marketplace and the plugin, so one checkout at one tag holds
everything (ADR 0001 section 1).

## Python package layers

Status: phases 1 and 2 built (ADR 0006, [plan](../plans/package-layers.md)). A layer imports
only from the layers below it, and `uv run lint-imports` checks this in CI with no exceptions.
`cli/` also never imports `adapters/` (ADR 0014). The same command checks it; the imports that
broke it before the check are listed in `pyproject.toml`, and that list only shrinks (issue #359).

Size and shape checks in CI: ruff fails a function with complexity over 10, too many branches or
statements, or more than 5 arguments (more than 5 positional ones in any case), and `print`
outside `cli/`; each exception is a per-line `noqa` with a comment saying why.
CI also runs one team step with the real Claude Code, a stand-in model and a real container
(`checks/`, outside the package and its layers).
`tests/test_file_size.py` fails a file in `src/` over 300 lines unless `[tool.vidhi.file-size]`
in `pyproject.toml` lists it with a reason, and the list only shrinks. pytest turns every warning
into an error.

How output and exit codes travel: a service returns a `core/outcome.Outcome` (the lines to print,
each marked for stdout or stderr, and the exit code) instead of calling `print` or `sys.exit`.
Only `cli/` prints, through `cli/output.py`, and only `cli/` exits. Adapters report problems they
cannot fix (a transcript that could not be saved, Claude's own error text) as `logging` warnings,
which Python shows on stderr when nothing else is set up. Only `config/` reads the environment.

| Layer | Folder | Modules today | Outside systems |
|---|---|---|---|
| Entry points | `cli/` | one module per command: `hook`, `step` (harness-step, and `harness-step issue "<rough line>"` for the interview, `harness-step onboard [area]` for onboarding), `review`, `ledger`, `rules`, `test_guard`, `ac_coverage`, `spec_check`, `secret_scan`, `walkthrough` (passes the old check), `ask_walkthrough` (the replies to `/walkthrough`, and the run), `doctor`, `metrics` (with the setup shared with `export`), `export`, `metrics_publish` (publishes written metrics files), `setup` (harness-init, the conversation with the owner), `move` (harness-move), `guided_setup` (`vidhi init`: the terminal walk and the one-step chat form), `issue` (harness-issue), `pipeline`, `page_criteria` (harness-page-criteria), `questions` (harness-questions), `test_dispute` (harness-test-dispute), `new_tests` (harness-new-tests, the engineer's own check of the new tests, which posts nothing), `explanations` (harness-explanations, the engineer's own check of explanations, which posts nothing), `architecture_review`, `claude_run` (the step runner built from the workflow's environment); `output` (prints an Outcome, exits) | the terminal |
| Use cases | `services/` | `parts` (asks the owner about a part of a plan that keeps going wrong, and acts on the answer), `choices` (keeps a choice back and asks it once it is challenged), `plan_work` (checks a plan run that may change the spec), `plan_asking`, `spec_gate`, `gate_input`, `team_post` (the one way a message to the owner is written; it refuses one without a state line), `status_phases` (the phase lines of a status comment, read from the PR), `pipeline_merged` (shows a merged ticket as done), `box_step` (one whole step with its commands in a container: the default branch's settings, the clone, services, installs, Claude, and the commits back), `box_claude` (starts Claude Code outside that container, with its commands sent inside, and the plugin check), `box_work` (services, installs and taking the commits out), `claude_run` (how and where Claude is started for a step), `box_watch` (ends Claude Code when the container, its way out or the guard stops working), `team_box` (starts the container for the team's commands and its way out), `box_commands` (runs, outside the container, a command the team asked for), `box_guard` (the guard's part in a step whose commands run in a container: freeze, check, release), `box_shell` (runs a command of Claude Code in the team's container), `test_runner` (the one way the project's tests are run, for the red check and the fix proof), `container_runs` (those runs in containers), `test_services` (the services one test run talks to), `test_settings` (the settings and checks for them), `images` (missing and old test images, and writing a setting), `run_step`, `prepared_run` (the one way a Claude run is prepared, for a step and for the terminal interview: the billing line, the locked-down environment, the plugin check and the guard check), `sign_in` (which Claude sign-in a run uses, asking Claude Code for this computer's saved one only when needed), `plugin_record` (the record of a step that stopped because the plugin did not load), `plugin_check` (before any team run, asks Claude Code with the run's own command line whether the vidhi plugin loads), `new_tests` (the coverage and red checks of the new tests, used after a tests step and by harness-new-tests, and the failing output), `around_step` (the gates with their replies and pins, and the checks after a tests, plan, plan challenge or triage step, and the replies after a plan or spec review), `risks` (the risk list, closing accepted risks and the security mark), `plan_refusal` (what a plan is missing, and the comment that stops it), `plan` (the specs' plan review line, the plan check, where the plan stands now, the early approval replies, the pin, the `/revise-plan` requests and the message that one reopens an approved plan), `plan_files` (which plan files belong to a PR, and whether they read as they did at a commit), `plan_lock` (refuses a push that changes the approved plan in a tests step), `plan_problem` (the engineer's report that the approved plan is wrong), `early_spec_approval` (answers the spec approvals that QA's first review overtook), `spec_standing` (notes the commit a spec approval was given for, and which criteria changed since), `ruling_gate` (the engineer waits for the owner's rulings), `answer_check` (whether a step's comment answers its questions), `plan_challenge` (the check after a plan challenge, and taking back one that did not finish), `step_result` (whether a step left its result on GitHub, and what is missing), `self_check` (the check after a build or a fix, and putting back the findings it leaves out; also what a changed plan's self-check leaves out), `qa_gate` (QA waits for a clean review, the page status for both), `one_comment` (writes one comment per kind again), `explanations` (which files are checked and the comment, and the check the engineer runs itself), `check_scope` (the notice that tells a review or QA how big its check is, and the fields a fix's record holds), `ledger_load` (reads the findings list of a PR), `update_branch` (starts and checks the merge of the default branch into a conflicting PR), `test_dispute` (posts the engineer's test dispute and reads where the disputes stand), `page_status` (the harness's own step, with no Claude run), `interactive_step` (the issue interview in the owner's terminal: its checks, then Claude Code without `-p`), `interview_record` (the run record posted on the issues an interview created, with its tokens and cost on one of them), `create_issue` (notes a request, asks GitHub for the issue, notes the number), `run_by` (who ran a step, from the sign-in or the workflow's environment), `team_env` (the locked-down environment of one team run, used by `prepared_run`), `gates` (what each step waits for, one small function per gate, the fix round cap included), `design_comments` (the design gate's replies and the pin of the approved design), `review`, `owner_commands` (ledger changes, owner commands, mark ready), `github_settings` (the variables, secrets, ruleset and checks a version needs, and the changes setup makes), `label_settings` (the labels: the change setup makes and the health check's line), `guard_sign` (whether the guard was called in a team run), `questions` (asks the numbered questions with those still open, strikes out the answered ones), `tell_owner` (after a step on the owner's computer: the same message as on GitHub), `fix_loop`, `red_check`, `test_guard`, `ac_coverage` (finds the PR's spec and scenarios and runs the coverage check), `spec_check` (finds the specs a PR adds or changes and their base versions), `metrics`, `export`, `metrics_roots` (findings per root step), `metrics_questions` (the question counts of the PR's issue), `metrics_interview` (the interview's records on the issue a merged PR closed), `root_commands` (the `/root` comment), `metrics_weekly` (both from one read, published and summarised), `metrics_publish` (commits the metrics files and writes the summary; standard library only), `metrics_settings` (the metrics branch ruleset, environment and their checks), `walkthrough`, `doctor`, `move` (the places that name the version, the released versions, the write and the health check), `setup_files`, `setup_kinds` (the kinds of test setup writes), `secret_scan` (the PR scan), `pipeline` (who may start work, the queue), `architecture_review` (start, the report issue, what is kept), `architecture_raise`, `pipeline_run` (claim, run one step, carry on or stop), `run_start` (names the next run and starts it), `status_comment` (the one status comment on the issue and its PR, and its only writer), `issue_prs` (the PRs that close an issue, split into its own and those shared with a lower one), `ticket_totals` (posts every run record, then finds the ticket's issue and PRs, reads their records and has the totals line written), `pipeline_status` (the same for the features a run is not working on), `check_findings` (what a review round says about each earlier finding), `defer_finding` (the owner's `/defer`: the issue and the reply), `pipeline_plan` (the next move, read from GitHub), `interview` (one event on an interview issue on GitHub: nothing, a reply, the labels, one product-owner run or the create), `interview_create` (writes the shown draft onto the issue), `interview_failed` (what a failed interview job says), `onboarding` (one event on an onboarding issue: nothing, or one onboard run), `existing_code` (whether a folder has code, for setup), `guided_setup` (the steps of `vidhi init` in order, each reading its state from the computer, the project and GitHub; no progress is saved), `page_criteria` (reads the product pages of a base commit) | only through adapters |
| Wiring | `config/` | `env` (approvers, trusted accounts, rules folder, project folder, run role, transcripts folder, the environment for child processes), `wiring` (`client_for`, the one place a `GitHubClient` is built; the local App check; the agent token added to a run's environment, and the client that writes the totals as the agent App) | the environment |
| Adapters | `adapters/` | `computer` (this computer's programs, saved user variables and the `vidhi` command file), `box_files` (reads the container's file of commits), `door` (the proxy that is the team container's only way out: tunnels to listed websites and hands the harness's own commands on to be run outside), `door_client` (asks the proxy, from inside the container, to run a command), `box_install` (installs the harness with its own Python for use inside the team's container), `box_forward` (inside the container, a local address for the proxy's socket), `team_clone` (makes the team a clone of its own, sets aside the default branch's settings and instructions, and brings the team's commits back into the harness's checkout), `box_bundle` (run inside the container, writes the step's new commits into one file), `git_bundle` (carries the container's commits to the harness's checkout and makes a copy of them with the default branch's settings), `door_commands` (takes the container's requests for the harness's commands, a few at a time), `door_connections` (its connections and the bytes it moves), `github_rest` (GitHub REST over httpx), `github_files` (lists a commit's files, adds a commit to a branch, the issues a PR closes, read with a CommonMark parser so that examples do not count), `github_issues` (read, list by label, open and update issues, shared by the pipeline and the architecture review), `github_pipeline` (linked PRs, workflow dispatch, one comment by id, the test guard's latest run and its re-run), `github_architecture` (merged PRs, the latest release), `github_cli` (one `gh api` call with the owner's sign-in), `app_token` (the agent App's token), `git` (`run_git`, the fixed-format diff reader, replacing a folder from another commit), `freeze` (keeps the team's container frozen while any file tool runs: the list of calls that hold it and its lock), `box_supervise` (runs inside the container: one command, ended with everything it started when the caller goes away), `claude_cli` (`claude -p`: its command line, locked-down environment and output), `claude_interactive` (Claude Code opened in the owner's terminal, for the issue interview), `telemetry` (a server on 127.0.0.1 that receives that Claude Code's usage reports), `processes` (commands with a time limit), `local_runs` (one test file, with an empty home and no keys), `docker` (the containers tests run in; a killed command keeps its container a second longer, so Docker can tell that memory ran out), `registry` (an image's digest and build date), `issue_account` (the interview's temporary account file), `transcripts`, `launcher`, `metrics_source`, `git_branch` (commits files to a branch of their own) | GitHub, git, Claude Code, Docker, image registries, the file system |
| Core | `core/` | `guided_setup` (what a setup step can be, which one comes next, the programs setup needs), `parts` and `part_findings` (what is said about a finding's part, the question, the answers, and which findings wait), `choices` (choices kept back, and the records of a plan run that may change the spec), `plan_moves`, `team_message` (the three states a team message starts with), `problem_text` (one problem in plain words with the comments that rule on it, and texts cut only at the end of a sentence), `phases` (where the spec, plan, tests and code of a ticket stand), `team_github` (what the team may read, search for and label), `test_runs` (the limits and results of a test run), `new_tests_report` (the words and exit code of harness-new-tests, and what could not be judged), `images` (image names, the suggestion and the words about them), `package_sites` (the websites each language's packages come from), `toml_text` (changes one setting in a TOML file), `door_rules` (which websites may be reached from the team's container), `file_reach` (where a team's file tools may go while its commands run in a container), `box_env` (the settings the team's commands have inside the container, none secret), `box_commands` (which of the harness's commands the container may ask for, and the shape of the request), `runners` (a kind of test and the checks of its settings), `service_settings` (the services a kind of test names), `settings_values` and `settings_file` (reading single settings), `test_files` (which files are tests, and of which kind), `test_verdict` (reads a test report and judges each failure), `fix_proof` (what a fix's test must show before and after), `github` (comment and PR types, the `GitHub` protocols), `project`, `claude_sign_in` (the sign-in decisions: subscription or API key, never both, and what differs between them), `named_parts` and `issue_shape` (what every issue must hold), `plain_words` (what a reviewer writes with a finding for its issue), `document_parts` (the parts a plan and a walkthrough need), `pipeline_stops` (the stops that name findings), `status_comment` (the words of run names and of the status comment), `version_places` (where a project names the harness version, and rewriting only that), `release_notes` (what releases ask a project to do), `steps` (step to role table, limits), `constants` (shared variable names and PR labels), `labels` (every label the harness uses, with its meaning), `commands` (the table of approver commands), `context` (`PrContext`: the project, GitHub client, approvers and trusted accounts every PR operation works with), `outcome`, `json_text` (byte-keeping edits to a JSON file's text), `ledger`, `markers`, `run_record`, `run_figures` (a run's time, turns and estimated cost in words), `ticket_totals` (adds a ticket's run records up into its totals line), `interview_usage` (reads and adds up the usage reports), `issue_account` (the account's line formats and how to read them), `interview_guard` (what a terminal interview may not do, used by the guard), `base_list` (what no team run may do, for the guard and as Claude Code deny rules in `team_settings.json`), `run_output` (what a run's stream-json says: plugins loaded, the team's last message, masked and capped), `pr_record`, `guard`, `shell_forms` (which shell or interpreter a word names, the inline code it is given, and whether it reads code from a pipe; used by the guard), `shell_text` (reads a command as the shell does and tells its commands from text that is only passed on; used by the guard), `shell_words` (splitting a command into parts and words, and finding its program), `step_result` (what each step must leave on GitHub, and what is missing), `rules`, `owner`, `evidence`, `paths`, `step_approval` (whether the latest run of a step is approved), `design_gate` (whether the latest design is approved, and the pin's text), `plan_gate` (the same for the plan, whether a spec needs the review, criteria and promises with no planned test), `plan_standing` (whether the plan was challenged, its open findings, and whether an approval counts), `plan_record` (the saved approvals and the commit each was given for), `round_limit` (which round limits the owner's latest `/fix` still allows one more run past), `bug_triage` (whether triage waits for the owner's answer about an accepted risk), `written_answers` (whether a comment answers the headings it must), `risks` (the rules of a risk a plan offers the owner), `pipeline_trigger` (the events that start the pipeline), `screens` (whether a spec PR changes screens, from the `screens` label and who applied it), `design_system` (reading the `[design] system` paths), `ac_coverage` (reading a spec's criteria and comparing them with tags), `feature_tags` (reading scenarios and their tags from a feature file), `spec_check` (format problems and warnings in a spec, and which are new since the base), `root_steps` (the root steps and reading `/root`), `root_line` (the line of the spec or plan a finding points to), `self_check` (what the engineer's self-check leaves out), `reviewed` (whether a check has seen the current code, and where a step's work began), `questions` (the text of the questions, reading them back, striking them out, the example answer), `question_counts` (reading the question counts on an issue), `spec_pr` (whether a PR only changes specs and product pages, and which spec review findings are open, block or could not be closed by the team), `proof_table` (what is wrong with a spec's proof table), `spec_approval` (which spec approvals count, the reply to one that came too early, the note of its commit, and the criteria that changed since), `secret_scan` (patterns and masking), `pipeline` (the next step or stop), `pipeline_state` (what is known about a PR, and the move chosen from it), `next_step` (what the owner does at a stop, as one message), `architecture_report` (the report's format and its checks), `architecture_review` (source files, markers, `/raise`, the refused-report heading), `architecture_settings` (the `[architecture-review]` table), `interview` (the interview label, the short marker, and what each event on an interview issue starts), `interview_draft` (the draft file, the draft comment and reading it back), `onboarding` (the onboarding label and what each event on an onboarding issue starts), `red_output` (the comment that shows how new tests fail), `explanations` (Python code with no docstring), `check_scope` (whether a review or QA after a fix may look at the fix only, and the words of the notice), `page_status` (which product page rows a PR marks as built), `page_criteria` (reading the rows of a product page's table, which of them a bug can break, the next free id) | none |

`release.py` (vidhi-ai's own release script) stays at the package root until phase 3 moves it
out of the shipped package.

## What stays in each project

`.claude/settings.json` (marketplace pin, `enabledPlugins`), `.harness/project.toml` (paths, roles,
owner-only areas, extra secret files, caps, `[rules] stack`, `vidhi_version`), `.harness/rules/`, workflow callers, issue
forms, repository variables (`HARNESS_OWNER` as the approver list, `VIDHI_AGENT_SLUG`,
`VIDHI_AGENT_APP_ID`, optional `VIDHI_AUTO_REVIEW`), two secrets that only `review.yml` and `step.yml` read
(`CLAUDE_CODE_OAUTH_TOKEN` or `ANTHROPIC_API_KEY`, never both, and `VIDHI_AGENT_KEY`, spec 004
AC16), the default branch's ruleset, for
the weekly metrics a deploy key, its private half as `VIDHI_METRICS_KEY` in the environment
`vidhi-metrics`, and the ruleset of the branch `vidhi-metrics` (ADR 0007), and all data: ledger and
run records on PRs, metrics files. On the owner's computer the App key stays
a file outside every repository (`VIDHI_AGENT_KEY_FILE`, `VIDHI_AGENT_APP_ID`, spec 003 AC3).
Run transcripts are the exception: a local run keeps its own on the machine that ran it, outside
the repository (`VIDHI_TRANSCRIPTS_DIR`, default `~/.vidhi/transcripts`), named by project
(spec 002 AC44). A review on GitHub keeps its transcript as a 90-day run artifact only in a
private repository, and none in a public one (spec 004 AC18).
The harness never reads one project's data from another (spec 001 AC16).

## Identity and trust boundaries

| Actor | Identity on GitHub | Can | Cannot |
|---|---|---|---|
| Owner, approvers | their own login | pass gates, merge, change settings | (bypass only for the owner, by ruleset) |
| Agents | the project's agent GitHub App (`<slug>[bot]`, any name; the owner's is `vidhi-agent`) | push branches, open PRs, comment | approve, merge, push to the default branch, write `.github/workflows/` |
| Workflows | `GITHUB_TOKEN` or the App token | run checks, post status | pass a gate |
| Metrics run | the project's deploy key (ADR 0007) | write the `vidhi-metrics` branch, and any other branch no rule protects | write the default branch; pass a gate |

Secrets never reach an agent: the guard blocks reading secret files, and `harness-step` gives the
run only the App token and the Claude token, never the App's key. A CI scan and masking of
everything the harness posts catch what slips through (spec 001 AC25 to AC28).

The metrics key is used by one job, which only the default branch may run and which installs no
package; the job that reads GitHub does not have it.

Defences, in layers: the guard hook (role write areas, the floor, secret reads, no merge or approve), the App's
missing Workflows permission, the branch ruleset (PR only, 1 approval, checks green, owner on the
bypass list), and the owner's review. Each layer assumes the one before it can be bypassed.

## How one step runs

```mermaid
flowchart LR
  owner[Owner or workflow] -->|harness-step spec 12| step[harness-step]
  step -->|reads| cfg[.harness/project.toml]
  step -->|mints token, local runs| app[Agent GitHub App on the project]
  step -->|claude -p /vidhi:spec, HARNESS_ROLE, caps| cc[Claude Code with vidhi plugin]
  cc -->|every tool call| guard[harness-hook guard]
  cc -->|loads rules| rules[harness-rules show role]
  cc -->|posts and pushes as App| gh[GitHub issue or PR]
  step -->|run record| gh
```

In Actions the job mints the App token with `actions/create-github-app-token` and passes it to
`harness-step` (ADR 0001 section 6). The review on GitHub does this through `harness-review run`,
which calls the same `run_step` with `--plugin-dir` set to the vidhi checkout (ADR 0005).

Before Claude runs, `harness-step` applies the approvers' `block R3` comments and checks the gates
(an approver's `/approve-spec` before `tests`, no open blocking test finding before `implement`).
Claude runs with a minimal environment and an empty home of its own. After a clean `tests` step
it runs the red check. A walkthrough runs only when an approver comments `/walkthrough`, in its own
job beside the feature's steps. `walkthrough.yml` still passes the status `harness/walkthrough` for
projects that require it.

The guard lets everything through when `HARNESS_ROLE` is unset (the owner's own sessions) and
blocks, failing closed, anything outside the role's areas, anything in the floor (`.harness/`,
`.claude/`, `.github/`, `CLAUDE.md`, `.env*`) or the project's `forbidden` list, merges and
approvals.

## Versions in a project

Three places name the version and `harness-doctor` checks they match: the marketplace `ref` in
`.claude/settings.json`, every `@vX.Y.Z` in workflow callers, and `vidhi_version` in
`.harness/project.toml`.
