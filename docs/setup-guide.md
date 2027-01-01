# Set the harness up in a project

This guide takes you from a repository with no harness files to a first team run on a small issue.
It works for a new, empty repository and for a project that already exists. Follow the steps in
order. Each one says what it is for and how to tell that it worked.

"Project" here means your application repository, never the harness repository
(`rsoman/vidhi-ai`). Other words are defined in [Words used](product/README.md#words-used).

Read this guide at the version you set up: on GitHub, switch the branch picker to the tag, for
example `v0.3.0`. The setup command and `harness-doctor --github` exist from the first release
after v0.1.0. Step 1 sets up a short `vidhi` command that runs the harness's tools at the version
this computer uses.

> **One version per computer.** For now,
> every project on this computer must use the same harness version,
> and moving one project to another version means moving them all.
> Claude Code keeps one copy of the harness's marketplace per computer, so two projects pinned to
> different versions would keep switching it (issue #28 may relax this later).

Time to set up: not measured yet. Vaikhari's setup is the guide's first real run, and the time it
took will be recorded here.

## Guided setup

Available from vidhi 0.4.0: the lines below work once that version is released. It walks you through the steps below, in order, and skips what is
already done. It asks before each change, never takes or prints a key or token, and ends with what
is left for you. Run it again at any time to carry on.

It works from an empty folder, from code that is not on GitHub yet and from a repository on
GitHub. Before anything is published it looks through every commit for keys and tokens. It knows
only some kinds. It creates the repository (private unless you ask for public), and on a repository
with code it brings the harness's files in a pull request that you merge.

It also sets up your agent App (step 2 and step 3 below): GitHub opens with the App filled in, you
click **Create**, and the key is saved in `.vidhi` in your home folder. On Windows, your home
folder's own permissions protect that file. You can instead use an App you already have. It then
asks you to install the App and checks its permissions.

On a computer with nothing installed for the harness, open a terminal in your project's folder and
paste one line. It installs `uv`, then starts the guided setup, which names any other tool that is
missing and offers to set up the `vidhi` command.

Windows, in PowerShell:

```
irm https://raw.githubusercontent.com/rsoman/vidhi-ai/v0.3.0/install.ps1 | iex
```

macOS or Linux:

```
curl -LsSf https://raw.githubusercontent.com/rsoman/vidhi-ai/v0.3.0/install.sh | sh
```

Once you have the `vidhi` command, the same is `vidhi init`.

To do it inside Claude Code instead, install the plugin first (it needs `uv`), then type
`/vidhi:init`:

```
claude plugin marketplace add rsoman/vidhi-ai#v0.3.0
claude plugin install vidhi@vidhi
```

The steps below are the same setup by hand.

## Step 1: Install the tools

**What it is for:** the harness runs inside Claude Code, and its command-line tools run through
`uv`. You install nothing from the harness itself: Claude Code fetches the plugin, and `uvx` runs
the tools from the version's tag.

1. Claude Code 2.1.295 or later, signed in with your Claude subscription, or an Anthropic API key
   in `ANTHROPIC_API_KEY` (see [Subscription or API key](#subscription-or-api-key)).
2. `uv` on PATH ([install guide](https://docs.astral.sh/uv/getting-started/installation/)).
   It brings its own Python.
3. `git` on PATH.
4. GitHub CLI `gh`, signed in as you with `gh auth login`. You need admin rights on the project to
   apply its GitHub settings.

5. The `vidhi` command: one user variable that holds this computer's harness version, and a
   short function that runs the harness's tools at that version through `uvx`, so you never
   install them. Replace `0.3.0` with the version you set up.

   On Windows, in PowerShell:

   ```
   setx VIDHI_VERSION "0.3.0"
   notepad $PROFILE
   ```

   and add this line to the profile (create the file if Notepad asks):

   ```
   function vidhi { uvx --from "git+https://github.com/rsoman/vidhi-ai@v$env:VIDHI_VERSION" @args }
   ```

   On macOS or Linux, add these two lines to your shell's profile (`~/.zshrc` or `~/.bashrc`):

   ```
   export VIDHI_VERSION="0.3.0"
   vidhi() { uvx --from "git+https://github.com/rsoman/vidhi-ai@v$VIDHI_VERSION" "$@"; }
   ```

   The guided setup writes a small `vidhi` program file in `.local/bin` of your home folder
   instead of the profile line. Both run the same thing; if you have the profile line, it is used.

   Moving this computer to another version: set `VIDHI_VERSION` to it, open a new terminal, then
   [move each project](#move-a-project-to-another-version). If a project still names the old
   version, `vidhi harness-doctor` says so instead of checking it with the wrong version.

**It worked when:** `claude --version`, `uv --version`, `git --version` and `gh auth status` each
answer in a new terminal (PowerShell on Windows), and `vidhi harness-init --help` prints the setup
command's help (the first run takes a few seconds while `uv` fetches the version).

## Step 2: Create your own agent App

**What it is for:** the team posts and pushes under your own agent App, never under your login,
so its comments can never pass a gate meant for you. You create your own agent App; it is not
shared with anyone else's projects.

1. On GitHub, open **Settings > Developer settings > GitHub Apps > New GitHub App**.
2. Name it (for example `yourname-team`). The name in its URL is its **slug**; write it down.
3. Homepage URL: your project's URL. **Webhook**: untick **Active**. The harness needs no webhook.
4. Repository permissions:
   - **Contents**: read and write
   - **Issues**: read and write
   - **Pull requests**: read and write
   - **Checks**: read (the architecture review's agent reads CI results)
   - **Actions**: read (the same)
   - **Workflows**: no access
   - Metadata: read (GitHub sets it)
5. "Where can this GitHub App be installed?": **Only on this account**.
6. Create it. Write down its **App ID**. Under **Private keys**, generate a key: a `.pem` file
   downloads.
7. **Install App**, choose **Only select repositories** and pick the project.
   Install it only on your own projects.

**It worked when:** the App's page shows the App ID, one private key, and under **Install App**
the project as an installed repository.

## Step 3: Keep the private key on your computer

**What it is for:** the private key lets anyone act as your agent App.
The private key stays on your computer, outside every repository. The one copy that leaves it
is the GitHub secret `VIDHI_AGENT_KEY`, because the workflows `review.yml` and `step.yml` work on
GitHub as your agent App (step 6). No other workflow of this version needs the key.

1. Move the `.pem` file to a folder outside any repository, for example `~/.vidhi/` (on Windows
   `C:\Users\<you>\.vidhi\`).
2. Set these for your user, so every terminal and Claude Code session gets them:

| Variable | What goes in it |
|---|---|
| `VIDHI_AGENT_KEY_FILE` | the full path of the `.pem` file |
| `VIDHI_AGENT_APP_ID` | the App ID from step 2 |
| `HARNESS_OWNER` | your GitHub login (and other approvers', comma-separated) |

On Windows (PowerShell), for example:

```
setx VIDHI_AGENT_KEY_FILE "C:\Users\you\.vidhi\yourname-team.pem"
setx VIDHI_AGENT_APP_ID "1234567"
setx HARNESS_OWNER "your-login"
```

On macOS or Linux, add `export` lines to your shell's profile. Open a new terminal afterwards.

**It worked when:** a new terminal prints the three values (`echo $env:VIDHI_AGENT_APP_ID` in
PowerShell, `echo $VIDHI_AGENT_APP_ID` elsewhere), and `git status` in the project does not list
the `.pem` file.

## Step 4: Run the setup command

**What it is for:** it adds the harness's files to the project: the version pin, the project's
settings and the workflows that call the harness. It copies no harness code.

In the project folder (a git repository, new or existing), run:

```
vidhi harness-init
```

Without the `vidhi` command from step 1, the same is
`uvx --from git+https://github.com/rsoman/vidhi-ai@vX.Y.Z harness-init`, with your version's tag.

It then:

1. reads the repository name from the GitHub remote (it asks when there is none);
2. suggests the stack, the test folders, the protected areas, the approvers and the project's own
   required checks (the checks that ran on the default branch's latest commit) from what the
   repository holds, as defaults you accept with Enter. In a new, empty repository there is
   nothing to suggest, so it asks without defaults; `none` answers "nothing";
3. lists every file it will add. A file the project already has is never overwritten: it adds the
   harness's entries to `.claude/settings.json` and shows the merged file, and any other file
   that exists is left as it is and named;
4. writes only after you say yes, asks for the [test image and install commands](#name-the-test-image),
   then runs the health check. If you say no and the project
   already has `.harness/project.toml`, it goes on to the GitHub settings without the files, for
   example to create only the missing labels.

To run it without questions (for example to repeat a setup), give every answer as a flag:
`harness-init --help` lists them (`--checks` names the project's own checks), and `--no-input`
stops before writing if one is missing.

**It worked when:** it ends with `Wrote N files.` and the health check line
`vidhi X.Y.Z everywhere`. `git status` shows the new files, for example `.harness/project.toml`.

## Step 5: Check the files

**What it is for:** the setup command fills in sensible defaults, but you know the project. The
settings decide what the team may write and what it must never touch.

Open `.harness/project.toml` and check:

- `[project] required_checks`: the names of the project's own checks that must pass before merge,
  such as `["CI / test"]`. The harness does not run the project's full test suite (the test guard
  and the step checks cover the new tests only), so the project needs its own check that does, and
  this list names it. `harness-doctor --github` fails while the list is empty, or while GitHub
  does not require a listed check on the default branch.
- `[paths] forbidden`: folders no team member may change, added to the harness's own list.
- `[paths] tests`: where the tests live; the test guard freezes them after the test gate. The
  team writes the tests for each criterion as Gherkin scenarios in `.feature` files under these
  folders, tagged `@spec-NNN` (the spec's number) and `@ACn` (the criterion), and the coverage
  check reads those tags. Your project needs a runner for them, such as pytest-bdd for Python or
  a Gherkin runner for Playwright.
- `[roles.engineer] write`: the folders the engineer may change; add any code folder missing.
- `[rules] stack`: the languages and frameworks whose rules load.
- `[[runners]]`: the kinds of test; see [Kinds of test](#kinds-of-test).
- `[models]`: optional, a model for some steps; see [Choose a model per step](#choose-a-model-per-step).
- `[design]`: optional, where the design system lives; see [Name your design system](#name-your-design-system).

After any change, run the health check again:

```
vidhi harness-doctor
```

In a project that already exists, look at its `.github/workflows/` and `.claude/` for files from
an earlier, hand-made AI setup, such as its own AI review workflow. Remove them in the setup PR, or
every PR gets reviewed twice and the old rules compete with the harness's. Keep the project's own
CI, which runs its test suite: the harness does not run that suite on a PR.

**It worked when:** `harness-doctor` prints `vidhi X.Y.Z everywhere` and exits without problems.

### Kinds of test

Each `[[runners]]` table is one kind of test. Setup writes one for Python and one for TypeScript,
for each it finds; change the command if your project runs its tests another way. To add another
tool, such as a browser testing tool, add a table. The settings file has an example in a comment, above the kinds setup wrote.

| Setting | What it says |
|---|---|
| `prefix` | The folder that holds these tests (a whole folder, not the start of a name) |
| `cwd` | The folder the command runs in; it holds the tests |
| `files` | The file names that are tests, such as `["*.spec.ts"]`. Left out: `test_*.py`, `*.test.ts`, `*.test.tsx` |
| `command` | How to run one file; `{path}` is the file |
| `junit` | The extra words that write a JUnit XML report; `{junit}` is its place |
| `name` | What messages call this kind |
| `expected_types` | How the reported kind of a good failure starts. Left out: `AssertionError`, `NotImplementedError` |
| `expected_messages` | How the message of a good failure starts. Left out: those two, `assert ` and `expected ` |
| `errors_expected` | `true` when a failure the tool reports as an error can be a good one |
| `env` | Fixed values given to the tests, such as where a tool writes its report. Sign-ins and `PATH`, `HOME`, `USERPROFILE` are refused |

A new test must fail in an expected way: the code is not there yet or does the wrong thing. A test
whose setup is broken does not count. Capitals do not matter in the marks. A file that has a test's
name but is in no kind's folder stops the step. When a file fits two kinds, the first one runs it.
Playwright needs version 1.59 or later, because older ones report a failed check and a crash alike.

Browser tests run on GitHub, in a browser testing image. On your own computer they do not work: a
test run there gets an empty home folder and no browser path, so the installed browser is not found.

### A database or another service

On GitHub a kind of test can name services that are started for each test file, fresh, and removed
afterwards. The tests reach them at `localhost` on their usual ports, and nothing else: not the
internet and not the machine. For PostgreSQL:

```toml
[[runners]]
prefix = "tests/"
cwd = "."
install = ["sh", "-c", "python -m venv .venv && .venv/bin/pip install -r requirements.txt pytest"]
command = [".venv/bin/python", "-m", "pytest", "{path}"]
junit = ["--junitxml={junit}"]
env = { DATABASE_URL = "postgresql://postgres:test-only@localhost:5432/postgres" }

[[runners.services]]
name = "db"
image = "postgres:16"                # harness-init adds its digest on your yes
env = { POSTGRES_PASSWORD = "test-only" }
ready = ["pg_isready", "-h", "127.0.0.1"]
```

- `ready` is a command run inside the service until it succeeds, for 2 minutes at most. Check over
  the network address (`-h 127.0.0.1`), because some databases answer on a local socket before
  they accept connections.
- `env` under the service holds the values it starts with. `env` under the kind of test tells the
  tests how to connect. A password here guards nothing: the database holds only test data.
- Each service may use 4 GB of memory and 512 processes. Two services cannot use the same port.
- Services are read from the default branch. A service image needs a digest, as a test image does.
- On your own computer the harness starts no service: run the database yourself.
- The team's own commands, run while it writes code on GitHub, reach the services at `localhost`
  too. The services reach no website.

### Name the test image

On GitHub the tests the harness runs happen in a throwaway container with no network and no keys, so
the project names an image for them. `harness-init` suggests an official Python, Node or browser
testing image (Enter takes it), looks up its digest and writes both, so you never type a digest:

```toml
[tests]
image = "python:3.13@sha256:..."

[[runners]]
prefix = "web/"
cwd = "web"
image = "node:24@sha256:..."      # only when this kind of test needs another image
install = ["npm", "ci"]           # runs first, with network and no keys
command = ["npx", "vitest", "run", "{path}"]
junit = ["--reporter=junit", "--outputFile={junit}"]
```

- The image must hold git and every tool the install and test commands use. An official Python
  image has no `uv` and no `pytest`. Either name an image that has them, or install into the project
  folder, for example `install = ["sh", "-c", "python -m venv .venv && .venv/bin/pip install pytest"]`
  with `command = [".venv/bin/python", "-m", "pytest", "{path}"]`.
- When kinds of test need different images, such as Python and Node, setup asks for each.
- The install command runs in a copy of the code and installs into the project folder. What it puts
  anywhere else is lost. Leave it out, or answer `none`, when the image holds everything.
- The tests then run with no network. A test that needs the network, another service such as a
  database that is not [named as a service](#a-database-or-another-service), or past commits does not work. A browser test works when the image holds the browser
  and the test starts everything it opens.
- Images and commands are read from the default branch, so a change on a branch counts only after it
  is merged.
- Without questions, give `--image name:tag` and `--install prefix=command` (once per kind of test; the kind's name works in place of the prefix, which is needed when two kinds share a folder).
- Run `harness-init` again to add a missing digest or take the newer build of the same tag.
  `harness-doctor` warns when an image was built more than 60 days ago.

The team's own commands also run in a container on GitHub, in the `[tests] image`, in every step,
also the interview, onboarding and the reviews. So the project must name that image and list the
websites the commands may reach, such as where its packages come from:

```toml
[network]
allowed = ["pypi.org", "files.pythonhosted.org"]
```

`harness-init` suggests the package sites of the project's languages that are not listed yet, and
writes them on your yes: `pypi.org` and `files.pythonhosted.org` for Python, and
`registry.npmjs.org` for JavaScript and TypeScript.

To add a website, put its host name in `allowed`, such as `"proxy.golang.org"`: a whole name, with
no `https://`, path or wildcard. Only https is let through. The list is read from the default
branch, so it counts once it is merged.

The image must hold what every kind of test needs, and two kinds of test that give one name
different fixed values stop the step. `harness-doctor` names a missing default image and such
values, and notes an empty list.

Without the image or Docker a step does not start. Only listed websites can be reached, so a
missing one makes the install fail; the step's run record names it.

## Step 6: Set up GitHub

**What it is for:** the harness's checks read the approvers and the agent App's slug from the
project's GitHub variables, the default branch's ruleset makes sure nothing merges without a PR,
your approval and the harness checks, and the weekly metrics run gets a branch only it can write.

The setup command asks, after the files, whether to apply these settings now with `gh` or by hand
from this guide. If you choose now, it shows each change (the value today and the new value) and
asks before each one; it never sets or prints a key or token. If GitHub refuses a change, it says
which and why, keeps what it already made, and you can run it again to finish.

### GitHub settings this version needs

| Setting | Kind | Name | What goes in it |
|---|---|---|---|
| Approvers | repository variable | `HARNESS_OWNER` (the `owner_variable` in `.harness/project.toml`) | the approvers' GitHub logins, comma-separated |
| Agent App | repository variable | `VIDHI_AGENT_SLUG` | the agent App's slug from step 2 |
| Agent App ID | repository variable | `VIDHI_AGENT_APP_ID` | the App ID from step 2 (a number); read by `review.yml` and `step.yml` |
| Pipeline switch | repository variable, optional | `VIDHI_PIPELINE` | `on` lets your `ready` label and gate comments run steps; unset or anything else keeps it off. Read by `step.yml` |
| Automatic review switch | repository variable, optional | `VIDHI_AUTO_REVIEW` | `off` stops reviews from starting on their own; unset or `on` keeps them on. Read by `review.yml` |
| Claude subscription token (this or the API key, never both) | repository secret | `CLAUDE_CODE_OAUTH_TOKEN` | the token `claude setup-token` prints; read by `review.yml` and `step.yml`, which run Claude on your subscription |
| Anthropic API key (instead of the token) | repository secret | `ANTHROPIC_API_KEY` | a key from the Claude Console, billed for what it uses; read by `review.yml` and `step.yml` |
| Agent App key | repository secret | `VIDHI_AGENT_KEY` | the whole contents of the `.pem` file from step 3; read by `review.yml` and `step.yml`, which work as your agent App |
| Default branch | repository ruleset | `vidhi: default branch` | target the default branch; require a pull request with 1 approval; require the status check `test-guard / test-guard`; bypass list: Repository admin only |
| Metrics branch | repository ruleset | `vidhi: metrics branch` | target the branch `vidhi-metrics`; restrict creations, updates and deletions and block force pushes; bypass list: Deploy keys and Repository admin |
| Metrics environment | environment | `vidhi-metrics` | deployment branches: the default branch only |
| Metrics write key | environment secret, in `vidhi-metrics` | `VIDHI_METRICS_KEY` | the private half of a deploy key with write access; read by `metrics.yml` |

The repository secrets are read only by `review.yml`, `step.yml` and `architecture.yml`, and the environment's secret only by
`metrics.yml`. The setup command never sets or prints a secret: add them by hand. Each review on GitHub uses part
of your Claude subscription's limits, or is billed to your API key, like a review on your computer.

#### Subscription or API key

A project uses one of the two, on GitHub and on each computer. With both, no team run starts and
the message says to remove one.

- **Subscription:** the secret `CLAUDE_CODE_OAUTH_TOKEN` on GitHub; on a computer, your Claude Code
  sign-in.
- **API key:** the secret `ANTHROPIC_API_KEY` on GitHub; on a computer, the environment variable of
  that name. A key is billed for what it uses. Anthropic sets spending limits for it
  ([rate and spend limits](https://platform.claude.com/docs/en/api/rate-limits)); the harness has no
  limit of its own.

On a computer, a key beside a signed-in subscription stops the run, also when you keep the key only
for other tools. The API key support has not been tried with a real key yet.

By hand:

1. **Settings > Secrets and variables > Actions > Variables > New repository variable**, once for
   each variable above.
2. **Settings > Secrets and variables > Actions > Secrets > New repository secret**, once for each
   secret. With `gh`, from the project folder: `gh secret set VIDHI_AGENT_KEY < <path of the .pem>`
   and `gh secret set CLAUDE_CODE_OAUTH_TOKEN` or `gh secret set ANTHROPIC_API_KEY` (it asks for the
   value, so it never lands in your shell history).
3. **Settings > Rules > Rulesets > New ruleset > New branch ruleset**: name it, set
   **Enforcement status** to Active, add **Repository admin** to the bypass list, add the target
   **Include default branch**, tick **Require a pull request before merging** with 1 required
   approval and **Require status checks to pass** with the two checks above. GitHub suggests a
   check's name only after it has run once; type it in if the list is empty.

Also add your project's own checks (the jobs that run its test suite) to the same ruleset's
required checks, and name them in `required_checks` in `.harness/project.toml` (step 5). The
harness does not run the project's full test suite, and the test guard does not run your tests.
`harness-init` requires the checks you name, together with the harness's own, and
`harness-doctor --github` fails until GitHub requires each of them.

Rulesets on a private repository need a paid GitHub plan, and limiting an environment to one
branch may need one too.

### Labels this version needs

The setup command shows the missing ones as one change named `labels` and creates them when you say
yes. It never changes or removes a label that exists, so you may give them your own colors and
descriptions. If GitHub refuses one, the command names it, creates the others and ends with an error;
run it again to finish. `harness-doctor --github` fails while a label is missing and names all of them.

| Label | What it means | Who sets it |
|---|---|---|
| `ready` | An approver starts the pipeline on this issue | an approver |
| `interview` | An approver asks the product owner to write an issue from this rough line | an approver |
| `onboarding` | An approver asks for a description of the existing code of one area | an approver |
| `screens` | An approver says that this spec changes screens, so it needs a design | an approver |
| `re-review` | Someone asks for a new review; the harness takes the label off again | any person who may label, never the agent App |
| `feature` | The issue asks for something new | the product owner, or the issue form |
| `bug` | The issue reports something that does not work | the product owner, the engineer, or the issue form |
| `follow-up` | The issue holds work that was left over from a pull request | the engineer |
| `owner:ai` | The team wrote this pull request | the team |
| `owner:human` | A person wrote this pull request; the metrics count it apart | you |
| `ai:spec-review` | The spec in this pull request waits for the owner's approval | the product owner |
| `ai:needs-human` | The harness stopped and waits for the owner | the harness or the team |
| `ai:needs-spec` | No criterion covers this bug, so a spec has to say first what is right | the lead engineer |
| `ai:stuck` | The harness tried the same thing too often and waits for the owner | the harness |
| `ai:disputed` | A finding is disputed and waits for an approver's ruling | the harness |
| `ai:ready-to-merge` | All steps are done; the owner can review and merge | the harness, after your `/vidhi:run` |
| `ai:pipeline` | The pipeline started this work | the harness |
| `ai:queued` | The pipeline starts this issue when the one before it is done | the harness |
| `ai:running` | The pipeline is running a step for this issue | the harness |
| `ai:pipeline-halted` | Claude refused all work, so the pipeline waits | the harness |
| `ai:architecture-review` | The report of an architecture review | the harness |

While the pipeline works on a feature, the issue and its PR each show one **Team status**
comment that starts with who is to act (`Your turn.`, `The team is working. Do nothing.` or
`Done.`), then the step that runs and where the spec, plan, tests and code stand. It says `Done.`
after the merge, which needs the `push` trigger in `vidhi-pipeline.yml` (change `main` there to
the project's default branch). The list of runs under **Actions**
names each run after the issue and the step.

By hand: **Issues > Labels > New label**, once for each label above.

### A public repository: allow the automatic review

Since 2 December 2026 GitHub blocks the `pull_request_target` event in every public repository
unless an Actions policy allows it. `vidhi-review.yml` (automatic review) starts on that event, so
in a public repository it never starts until you allow it, and each PR event shows a run that
failed at startup. A private repository needs nothing here. The architecture review needs no
policy: it starts only by hand or on a comment.

1. **Settings > Actions > Policies**, then add a policy.
2. Target the workflow file `.github/workflows/vidhi-review.yml`.
3. Restrict the events to the ones that file lists: `pull_request_target`, `workflow_dispatch`
   and `issue_comment`.
4. Leave the other limits unset and save.

`harness-doctor --github` does not check this policy yet. Why the harness keeps this event:
[ADR 0008](adr/0008-actions-policy-for-pull-request-target.md).

### The weekly metrics run

`vidhi-metrics.yml` runs every Monday and keeps `prs.csv` (one row per PR) and `export.jsonl`
(run records and findings) on the branch `vidhi-metrics`. It uses no Claude model. It writes with a
deploy key of its own, because GitHub does not let a personal repository name a workflow as a
branch's only writer.

Add the key once, after the ruleset and the environment (the setup command can create both). From
the project folder, in a temporary folder outside any repository for the two key files:

```
ssh-keygen -t ed25519 -C vidhi-metrics -f <temp folder>/metrics-key
gh repo deploy-key add <temp folder>/metrics-key.pub --allow-write --title vidhi-metrics
gh secret set VIDHI_METRICS_KEY --env vidhi-metrics < <temp folder>/metrics-key
```

`ssh-keygen` asks for a passphrase twice: press Enter both times, because the workflow cannot type
one. Then delete both files. In PowerShell, pipe the file instead of `<`:
`Get-Content -Raw <file> | gh secret set VIDHI_METRICS_KEY --env vidhi-metrics`.

- **By hand on GitHub:** **Settings > Environments > New environment** `vidhi-metrics`, and under
  **Deployment branches and tags** choose **Selected branches and tags** and add only the default
  branch.
- **Run it now:** **Actions > vidhi metrics > Run workflow**. With a start date it covers only the
  PRs opened since then, keeps the files with that run for 90 days and leaves the branch alone.
- **Read earlier weeks:** `git log -p origin/vidhi-metrics -- prs.csv`.
- **Replace the key:** add a new deploy key and secret the same way, then delete the old key.
- GitHub switches scheduled workflows off in a public repository after 60 days without activity;
  switch it on again in the Actions tab.
- If your hosting builds every branch, exclude `vidhi-metrics`.

**It worked when:** this prints only `ok:` lines:

```
vidhi harness-doctor --github
```

It checks the variables (not the optional switch), the secrets by name, the default branch's
ruleset, the required checks, with your local key from step 3 that the agent App is installed, and,
when the project has `vidhi-metrics.yml`, the metrics branch's ruleset, the environment and the
name of its secret. So until the key is added, this reports it missing. A line that starts with `not checked:`
names what it could not read; fix the cause and run it again.

## Step 7: Open and merge the setup PR

**What it is for:** the harness's files reach the default branch through a PR, like every later
change.

1. Commit the new files on a branch and open a PR.
2. The `vidhi test guard` check runs on it. The review does not: its
   caller runs from the default branch, so reviews start with the first PR after this one.
3. Merge it. You cannot approve your own PR, so as the repository admin you merge it through the
   ruleset's bypass.

**It worked when:** the PR is merged and `.harness/project.toml` is on the default branch.

## Step 8: Your first team run on a small issue

**What it is for:** it proves the whole chain: the plugin loads, the hooks guard each step, and the
team posts under your agent App.

1. Open the project in Claude Code and trust the folder. Claude Code offers to install the
   `vidhi` plugin from the project's marketplace: accept. The first session installs the harness's
   tools into the plugin's data folder; this takes a few seconds once per version.
2. In that terminal, make your GitHub sign-in available to `harness-step` for this session only:
   `$env:GITHUB_TOKEN = (gh auth token)` in PowerShell, `export GITHUB_TOKEN=$(gh auth token)`
   elsewhere. Team runs never receive it.
3. Open a small issue in the project, for example a one-line text change.
4. In Claude Code, run `/vidhi:run <issue number>`.

**It worked when:** a PR appears on the issue, opened by your agent App (`<slug>[bot]`), with a
spec for you to approve. The run stops there, at your first gate.

## Move a project to another version

**What it is for:** one command changes every place in the project that names the harness version
(`vidhi_version`, the plugin pin and each workflow line), so never edit them by hand. It exists
from version 0.3.0.

1. In the project folder, run the command of the version you want:

   ```
   uvx --from git+https://github.com/rsoman/vidhi-ai@vX.Y.Z harness-move
   ```

   To go back to a version older than 0.3.0, which has no `harness-move`, name it as the
   argument of a newer one: `...@v0.3.0 harness-move 0.2.0`.
2. Read the changes and what the release notes ask of the project, then answer `y`. The command
   writes the files and runs the health check. It needs `gh` signed in, to read the releases.
3. Do what the release notes ask. Coming from a version before 0.3.0, run `harness-init` of the new
   version once: it creates the labels the harness uses. Then open one PR with all the changes, and
   merge it.
4. Move every other project on this computer to the same version, set `VIDHI_VERSION` to it, open
   a new terminal and restart Claude Code.

**It worked when:** the command prints the health check without problems and the PR's checks pass.

## From a rough line to an issue

Start a requirement as one rough line and let the product owner shape it into an issue with you,
in your terminal:

1. In the project folder, with your App key set up as for step 8, run
   `vidhi harness-step issue "<rough line>"`. For the short Q&A, a few questions at a time, run
   `vidhi harness-step issue --short "<rough line>"`.
2. Claude Code opens in that terminal as the product owner. It names possible duplicates, asks one
   question at a time and waits for your answer, then shows the decisions and the draft.
3. Say yes to create the issue; the terminal shows its link. Leave the session before that, and no
   issue is created.

It runs only in a terminal: started without a line, outside a terminal or in a GitHub workflow, or
with a settings or App key problem, it lists every problem and does not start.

Away from your computer, run the same interview on GitHub, by comments. It needs the pipeline file
and the pipeline switched on (see "The pipeline on GitHub"):

1. Open an issue whose title or body is the rough line. For the short Q&A, start the body with
   `--short`.
2. Put the `interview` label on it. The product owner comments the possible duplicates, what it
   already knows and its first question.
3. The product owner asks the questions that do not depend on each other together, up to 8 in one
   comment, each with a recommended answer. Answer them in one comment by number, for example
   `1 yes, 2 b, 3 yes`. The reply starts one run, which asks again what you left out or did not make
   clear, then asks the questions that your answers opened, or comments the decisions and the draft
   at the end.
4. Comment `/create` once the draft is shown. The interview issue is updated: it gets the draft's
   title, body, labels and milestone, and a comment keeps what it said before. Further requirements
   from the same line open new issues. A `/create` before the draft only gets a reply saying the
   draft comes first. If a part fails, a comment names it; comment `/create` again. If it can never
   succeed, take the `interview` label off and put it back to start over.
5. Add the `ready` label to start the work. While the `interview` label is on, `ready` is taken off.

Close the interview issue or take the label off to stop; nothing is created. The interview runs
only on an issue an approver opened, and only an approver's label and comments start anything.
Each answer costs one Claude run that reads the whole issue,
so the terminal is the cheaper way when you are at your computer.

## Describe a project that already has code

A project built by hand has no specs and no product pages, so the spec step has nothing to check a
new requirement against. The onboard step checks what the code really does against what is written,
one area at a time, and ends with product pages the owner has approved. `harness-init` names it when
it finds code, and never runs it.

In your terminal, from the project folder, `harness-step onboard [area]` (through the shell
function, `vidhi harness-step onboard [area]`). With no area, the engineer proposes areas from the
code and you pick one. Then:

1. The engineer shows the commands it wants to run, and runs only the ones you agree to. Running
   code can change real data or call real services, so refuse any that could.
2. The engineer reports each behaviour as seen by running or only read, and the product owner
   reports what the specs and product pages say, apart from each other.
3. The product owner takes you through the gaps, one at a time, each with a recommended answer. For
   each you say the code is right, that it is a bug, or leave it open. A bug is written as not yet
   working, with a bug issue created on your yes; a gap left open is written nowhere.
4. The product pages arrive as one PR, with the gap report. It changes no code.

Each behaviour becomes a page criterion with an id such as `LES-3`, marked existing behaviour. A bug
in that behaviour goes through the bug step by that id, with no spec needed.

Away from your computer, put the `onboarding` label on an issue whose title or body names the area,
with the pipeline switched on. The gap report is commented on the issue, and each answer you comment
starts one run that records it and asks the next question. The runner is thrown away after each run,
so there is no command approval, and the run holds none of the project's secrets. The GitHub run
cannot run behaviour that needs a database, an outside service or a secret: it reports that
behaviour as only read, naming what was missing. In a public repository the gap report is public.
Close the issue or take the label off to stop; no PR is opened.

## Reviews on GitHub

Once the setup PR is merged, every PR in the project gets the independent review on GitHub
without you starting it, under your agent App's name:

- when a PR is opened ready for review, or a draft is marked ready;
- when a person adds the `re-review` label, for example after new commits. The label is taken
  off when the review starts, so you can add it again later. New commits alone start nothing.
- by hand: **Actions > vidhi review > Run workflow**, with the PR number. This works also while
  automatic review is off.

The review always uses the default branch's `.harness/` and `.claude/` settings, never the PR's,
so a PR cannot change how it is reviewed. For the same reason a PR that moves the project to
another harness version is refused on GitHub as a version mismatch: review it on your computer
with `harness-step review <pr>`.

A PR from a fork gets a note instead of a review. To switch automatic review off, for example
when your subscription is close to its limits, set the variable `VIDHI_AUTO_REVIEW` to `off`;
delete it or set `on` to switch it back on. A review that runs past 45 minutes or its turn cap
records no findings and leaves a note: add `re-review` to try again. In a private repository the
run keeps the review's masked transcript for 90 days; in a public one it keeps none, because
anyone signed in to GitHub could download it.

## The pipeline on GitHub

With the variable `VIDHI_PIPELINE` set to `on`, you work from GitHub: label an issue `ready` and
the team writes the spec and stops for you. After each of your gate comments (`/approve-spec`,
`/approve-design`, `/approve-plan`, `/revise-plan`, `/uphold`, `/dismiss`, `/defer`, `/fix`) it carries on to the next gate. It is off until
you set the variable; see one feature through by hand first. It runs on your Claude subscription or
API key.

- Your agent App needs Contents, Issues and Pull requests read and write (step 2).
- One feature runs at a time. Others wait, and their issue says behind which.
- When it stops, one comment that starts "What you do now" lists what to do, in order, with the exact
  comment to write. It is on the PR when there is one. A step on your computer posts and prints the
  same message.
- A PR is ready only when every finding is fixed, dismissed or put off. To put one off, comment
  `/defer R5 <why>` on the PR: the harness opens a `follow-up` issue for it. Only you can do that.
  Text below `/fix` goes to the engineer.
- A finished PR is ready to merge. To have the change explained first, comment `/walkthrough` on the
  PR, at any point; nothing waits for it. A project set up with an earlier version can remove `harness/walkthrough`
  from its required checks and then delete `.github/workflows/vidhi-walkthrough.yml`, in that order.
- To carry on a stopped feature, comment `/run-next` on its issue or PR, with any answers behind it
  or on the lines below it. Use it after answering the team's questions or after `block <id>`. The approval
  and ruling comments above carry on by themselves. Removing the `ready` label from the issue and
  adding it again also restarts.
- If Claude refuses the token or your limit is reached, the whole pipeline halts until you restart.
- Set the variable to anything but `on` to switch it off. Steps still run by hand.
- Keep `vidhi-pipeline.yml` even with the pipeline off: when you comment `/allow-test-change` or
  `/allow-protected-change` on a PR, this file runs the test guard again on the PR's latest commit,
  so the check shows your permission without a push. It runs no Claude. If it cannot, one comment
  on the PR says why and what to do. The health check names the file when it is missing.
- A bug is triaged, then reproduced by a failing test on its own PR, then built like a feature. A
  bug no criterion covers stops after triage.
- The workflow does not install your project's dependencies; your test runner command must.
- If an issue keeps the label `ai:running` while no `vidhi pipeline` run is active, remove that
  label by hand, then re-add `ready`.
- A PR belongs to its issue only when its description has a line starting `Closes #<issue>`,
  outside code blocks and comments. A PR that closes several issues belongs to the lowest one.
- The automatic review leaves the pipeline's PRs alone, since the pipeline reviews them itself.

## Keeping a correction as a rule

Comment `/add-rule python Keep checks in the service.` on any issue or pull request (`all` instead
of `python` for every file). The harness opens a pull request that only adds that line to your
rules in `.harness/rules/`. Approve and merge it to make it count. It works with the pipeline off,
and needs the project's `vidhi-pipeline.yml` workflow. If your default branch requires a check that
does not report on this pull request, merge it as an admin.

## The architecture review

A review of the whole codebase, which a review of one PR cannot give you. It needs the file
`.github/workflows/vidhi-architecture.yml` (`harness-init` writes it) and the settings the review
already uses. It runs only when an approver starts it, so start one when you want one, for
example before a release.

- Start one: **Actions > vidhi architecture review > Run workflow**, on the default branch. Only an
  approver's run counts. It reads every source file, so it costs much more than a PR review, and
  it can take over an hour in a large project.
- From your own computer: in the project folder, with your App key set up as for `harness-step`
  and `GITHUB_TOKEN` set to your own sign-in, run `harness-architecture-review start`. The report is
  still posted by the agent App; your own login decides whether you may start it.
- vidhi-ai reviews itself the same way. It has its own `.harness/project.toml` and its own caller,
  which calls the workflow of the same commit and runs the harness from that commit, so it works
  before a release exists and judges the code that reviews it. Locally, run
  `harness-architecture-review start` in a vidhi-ai checkout.
- The report is an issue labelled `ai:architecture-review`: verdict first, then what each part is
  for, findings ranked with evidence, and what to keep. A review that did not finish says so in the
  issue and is closed. It advises; it blocks no merge or release.
- To act on findings, comment `/raise A2 A5` on the report. Each finding becomes its own issue,
  linked to the report. The next review says which findings are fixed and which stand.
- Name another architecture page with `page` under `[architecture-review]` in
  `.harness/project.toml` (default `docs/system/architecture.md`).
- If a variable or secret is missing, the review's run fails and names it; the `/raise` job skips
  with a note instead of failing.
- The agent App needs Issues read and write, and Checks and Actions read, to include the project's
  check results; without them the report says it could not read them.

## Choose a model per step

Every step runs on `[project] model` unless you name another model for it under `[models]` in
`.harness/project.toml`. For example, to spend the strongest model where judgement matters most:

```toml
[models]
review = "opus"
review-tests = "opus"
```

- A key is a step name: `issue`, `spec`, `design`, `plan`, `choice-challenge`, `plan-challenge`, `tests`, `review-tests`, `implement`, `review`,
  `qa`, `triage`, `fix`, `bug`, `bug-repro`, `bug-check`, `page-status` or `walkthrough`. A value is any model name Claude Code
  accepts, such as `sonnet`, `opus`, `haiku` or a full model id.
- `page-status` is run by the harness itself, so a model named for it has no effect.
- The step runs on that model wherever it runs, on your computer or in the review on GitHub, and
  so does every subagent it starts.
- Stronger models use the shared subscription limits faster. Name a stronger model only for the
  steps where it pays off, and watch your limits for the first few runs.
- A step name the harness does not know, or an empty model, stops every command with a message
  that lists the valid steps; `harness-doctor` reports the same. A model Claude Code refuses fails
  that step before it does any work, naming the step, the model and the line to change.
- Each run record says which model the step ran on (`model=`) and whether it came from the step's
  own line or the project's (`model_from=step` or `project`), so `harness-metrics` and
  `harness-export` can compare steps and models.

Change it in a PR like any other harness setting: no team member can change `.harness/`.

## Name your design system

A spec that changes screens goes through the designer. An approver marks such a spec by putting the
`screens` label on its PR; a label put there by anyone else, the agent App included, is ignored. If
someone else removes or re-applies your label, `design` and `tests` refuse until you apply it again,
or apply and remove it.
Once the ACs are approved, the designer draws every state of each screen from your design system.
Name where it lives under `[design]` in `.harness/project.toml`:

```toml
[design]
system = ["docs/design/"]
```

- Each entry is a file or a folder inside the repository: tokens (colours, type, spacing),
  components, patterns and the visual-language record. An absolute path, or one with `..`, stops
  every command with a message naming the setting.
- The designer reads these and the existing screens the spec touches, and uses only what they
  hold. When a design needs something new, it proposes the addition in a separate comment and waits
  for your reply before any screen uses it. It may write these files once you approve, so the
  change is reviewed on the spec PR.
- With no `[design]` setting, an empty list, or a path that does not exist, the designer says so and
  proposes a minimal design system (colours, type, spacing and the few components the spec needs)
  for you to approve first. It never invents tokens inside a screen.

Change it in a PR like any other harness setting: no team member can change `.harness/`.

When you are happy with the screens, comment `/approve-design` on the spec PR. The tests do not
start on a spec with screens until you do, and a design revised afterwards needs a new approval.
Before the tests start, the harness posts a `Design approved` comment linking the version you
approved.

## Approving the plan

Before any test is written, run `harness-step plan <pr>` (the pipeline does it for you). The
engineer writes the plan in `docs/plans/` and stops. Then run `harness-step plan-challenge <pr>`: the
lead engineer looks for how the plan can fail and for a simpler approach. If it has findings, run
`harness-step plan <pr>` again, and the engineer answers each one. A finding the engineer rejects waits
for your `/uphold` or `/dismiss`. An approval counts only after the lead engineer has read the latest
plan and no plan finding is open; an earlier one gets a reply that says why.

To ask a question or request a change, write a
comment with `/revise-plan` on the first line and your questions below: the pipeline runs the step
again and answers. Without the pipeline, comment your questions and run the step again. When you are happy, comment `/approve-plan`. A plan revised
afterwards needs a new challenge and approval. A spec that says `**Plan review:** not needed` still gets a
plan, but no challenge, and the tests start without your approval.

## When something goes wrong

- **The command says the folder is not inside a git repository:** run `git init` or clone the
  project first.
- **Every tool call is blocked after the first session:** the plugin could not install its tools.
  Check that `uv` is on PATH and the network is up, then start a new session.
- **The review run fails with "Missing: ..."**: add each secret or variable it names (step 6).
- **The review run says GitHub refused the agent App's access:** check `VIDHI_AGENT_APP_ID`, the
  `VIDHI_AGENT_KEY` secret (the whole `.pem` contents) and that the App is installed on the
  project.
- **The review run says Claude refused the subscription token:** run `claude setup-token` again
  and replace the `CLAUDE_CODE_OAUTH_TOKEN` secret.
- **The run says Claude refused the API key:** check the key, its credit and its limits in the
  Claude Console, then replace the `ANTHROPIC_API_KEY` secret if needed.
- **The metrics run fails naming `VIDHI_METRICS_KEY`:** add the key to the environment (step 6).
  A push refused by a rule means the deploy key is missing, has no write access, or the ruleset's
  bypass list lacks Deploy keys.
- **`harness-doctor` names a version mismatch:** every place must name the same version. Do not
  edit them by hand: run `harness-move` (see
  [Move a project to another version](#move-a-project-to-another-version)).
