# Plan 003: Setup guide and setup command, technical design

Technical plan for `specs/003-setup-guide-and-command.md`. The spec says what and why; this plan
says how. Each check `Cn` names the spec AC it serves; tests are tagged `spec003_ACn`. The one new
decision (how the command reads and changes GitHub) is ADR 0004.

This plan is a change record. The current design lives in `docs/system/`.

## Facts this design depends on

Checked on 2026-12-15.

- `uvx --from git+https://github.com/rsoman/vidhi-ai@vX.Y.Z harness-init` builds the package at
  that tag and runs its entry point without installing anything into the project (uv docs, "Tools";
  the same `uvx --from` path the hooks and workflows already use). It needs `git` on PATH.
- A repository ruleset's `bypass_actors` entry `{"actor_type": "RepositoryRole", "actor_id": 5,
  "bypass_mode": "always"}` is the repository admin role. Read from the owner's own `protect-main`
  ruleset on `rsoman/vidhi-ai` (`GET /repos/rsoman/vidhi-ai/rulesets/28931575`), which the owner
  made by hand in GitHub's settings page. On a personal repository the admin is the owner (and any
  collaborator the owner made admin).
- `GET /repos/{r}/rules/branches/{branch}` returns every active ruleset rule that applies to the
  branch, each with its `ruleset_id`; `GET /repos/{r}/rulesets/{id}` returns `bypass_actors` only
  to a caller who can edit the ruleset. Checked on `rsoman/vidhi-ai`.
- A reusable workflow's check run is named `<caller job> / <called job>`, so the project template's
  test guard reports `test-guard / test-guard`. The walkthrough gate is the commit status
  `harness/walkthrough`. **Not yet seen in a project**: Vaikhari's setup is the first real run and
  confirms the check name (spec 003 assumption 1).
- Repository variables: `GET/POST /repos/{r}/actions/variables[/{name}]`, `PATCH` to change one.
  Secrets: `GET /repos/{r}/actions/secrets` lists names only, never values.
- No v0.1.0 workflow reads a secret other than `github.token`; they read the variables
  `HARNESS_OWNER` (through the project's `owner_variable`) and `VIDHI_AGENT_SLUG`.

## Contract

### `harness-init` (new console script, `vidhi.setupcmd`)

```
harness-init [--repository OWNER/REPO] [--id ID] [--stack A,B] [--tests A,B]
             [--protected A,B] [--approvers A,B] [--agent-slug SLUG]
             [--github now|manual] [--yes] [--no-input]
```

A list answer of `none` means an empty list. `--yes` confirms writing the files and, with
`--github now`, every GitHub change. `--no-input` asks nothing: an answer with a found default
takes it (and says so), an answer without one stops the command naming its flag (AC13).

Exit codes: 0 done (or declined), 1 a check failed or GitHub refused a change, 2 usage or a
missing answer.

### `harness-doctor --github` (new flag)

Runs the file checks as before, then the GitHub checks (AC19). Each GitHub check prints one line,
`ok`, `missing`, `wrong` or `not checked`, and anything but `ok` makes the exit code 1 (AC20).

## Changes

- `src/vidhi/setupfiles.py` (new): what the command finds in the repository and the files it
  would write. Pure functions over a folder, no prompts and no GitHub, so the AC8 to AC10 tests
  need no terminal.
  - `find_defaults(root)`: repository from the `origin` remote (https, `git@` and `ssh://` forms of
    `github.com`); stack from marker files at the root or one folder down (`pyproject.toml`,
    `requirements*.txt`, `setup.py`, `setup.cfg`, `Pipfile` give `python`; a `package.json` that
    depends on `react` with `typescript` or a `tsconfig.json` beside it gives `typescript-react`);
    test folders named `tests`, `test` or `__tests__` up to two levels down, skipping hidden
    folders, `node_modules` and virtual environments; `docs/adr/` as a protected area when it
    exists; the remote's owner as the approver. A repository with nothing but `.git` is empty and
    gets no defaults at all.
  - `available_stacks(rules_dir, root)`: the generic stack rules plus the project's own
    `.harness/rules/stack/`. An answer outside it is refused, so the written files always pass the
    health check (AC11).
  - `plan_files(root, template, answers, version)`: one `FileChange` per template file, action
    `add`, `merge` or `keep`. The template's three version stamps are rewritten to the running
    version (C1), and `.harness/project.toml` is filled in line by line, keeping its comments.
    The engineer's write areas are the source folders found (folders one level down holding a
    marker file, or `src/`) plus the test folders, `docs/plans/` and `docs/system/`. They are not
    asked, but they are in the shown file, and the owner reviews the PR.
  - `merge_settings(text, version)`: the harness's two entries in `.claude/settings.json`
    (`extraKnownMarketplaces.vidhi`, `enabledPlugins["vidhi@vidhi"]`). The existing file is never
    re-serialised. A small scanner finds each top-level object's members, and only new text is
    inserted, after the last member, in the file's own indent and line ending. The result is
    parsed again and must equal the old data plus the two entries, or the merge stops (C3).
  - Every other template file is owned whole by the harness: if it exists, it is kept and named.
- `src/vidhi/ghsettings.py` (new): the GitHub settings a version needs, read and written through
  the owner's `gh` (ADR 0004). `Gh` is a protocol with one call, `api(method, path, body)`;
  `GhCli` runs `gh api` with the body on stdin, and a fake stands in for tests. It holds:
  - `REQUIRED_VARIABLES`, `REQUIRED_SECRETS` (empty for this version), `REQUIRED_CHECKS`
    (`harness/walkthrough`, `test-guard / test-guard`) and the ruleset the command creates,
    `vidhi: default branch`;
  - `planned_changes(gh, repository, ...)`: one `Change` per setting with its value today, the
    new value and whether it already matches (AC15, AC16). Approvers are compared as sets;
  - `apply(gh, change)`: one call. A refusal comes back as text naming the change and gh's reason,
    masked by `vidhi.secretscan.mask` in case a value slipped in (AC17, AC18);
  - `github_checks(gh, project, app_check)`: the doctor's checks (AC19, AC20).
- `src/vidhi/setupcmd.py` (new): the conversation. Order:
  1. refuse with `HARNESS_ROLE` set: a team run never sets the harness up or changes GitHub;
  2. outside a git repository, stop (AC12, C5);
  3. collect every answer first, so `--no-input` stops before anything is written (AC13);
  4. print the one-version-per-computer notice (AC5), the file list and every merged file in full;
     ask; on no, write nothing (AC9);
  5. write with LF line endings, except a merged file that already used CRLF; run
     `doctor.check_project` and print its result (AC11);
  6. ask now or by hand; by hand prints the guide's section link and the values to set (AC14);
     now shows each change and asks before each (AC15), then lists made, skipped and refused.
- `src/vidhi/doctor.py`: `--github` flag. The agent App check uses the owner's local App key
  (`VIDHI_AGENT_KEY_FILE`, `VIDHI_AGENT_APP_ID`) through a new `apptoken.installed_app_slug`,
  because no `gh` sign-in can ask GitHub which Apps are installed on a repository. Without the key
  the check is `not checked` (AC20).
- `src/vidhi/apptoken.py`: `installed_app_slug(environ, repository)`, which reuses the JWT and
  `_call` code: the App's slug when it is installed on the repository, an error otherwise.
- `pyproject.toml`: `harness-init` script; the wheel bundles `project-template/` as
  `vidhi/_template`, as it already bundles `rules/`, so `uvx --from git+...` finds it (C2).
- `docs/setup-guide.md` (new): the guide (AC1 to AC5).
- `CHANGELOG.md`: setup steps replaced by a link to the guide (AC6); an Unreleased section.
- `README.md`: "Set it up in a project" points to the guide.
- No new dependency.

## Checks

- **C1** (AC7) Every version stamp in the written files equals the running version, whatever the
  template held.
- **C2** (AC7) The template is found in the built wheel (`vidhi/_template`) and in a development
  checkout (`project-template/`).
- **C3** (AC10) A merge keeps the old file as a byte-for-byte subsequence of the new one: only
  insertions. An existing `vidhi` marketplace at another ref is kept and named; the doctor then
  reports the difference.
- **C4** (AC10) Run twice, the second run lists every file as kept and writes nothing.
- **C5** (AC12) "Inside a git repository" is `git rev-parse --show-toplevel`; the files go to that
  top level even when the command runs in a subfolder.
- **C6** (AC4) A `vars.X` or `secrets.X` read by any workflow in `.github/workflows/` or
  `project-template/.github/workflows/` and missing from `ghsettings` or the guide's settings
  table fails vidhi-ai's tests.
- **C7** (AC17) No code path passes a token to `gh` or reads `gh auth`; the command's output in
  every test is free of the fake token the tests set in the environment.

## Windows

To check on the owner's machine before merge: `uvx --from git+...@<branch>` from PowerShell,
`gh` found through PATH by `subprocess` (no shell), a CRLF `.claude/settings.json` merged with
CRLF kept, and the prompt reading answers in Windows Terminal.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.
