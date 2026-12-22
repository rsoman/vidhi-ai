# Plan 035: The project names its required checks, technical design

Technical plan for `specs/035-the-project-names-its-required-checks.md` (issue #105). Tests are
tagged `spec035_ACn` in `tests/test_required_project_checks.py`. No new dependency and no new
decision record.

## Changes

- Settings: `[project] required_checks = [...]` in `.harness/project.toml` (AC1). `core/project.py`
  reads it into `Project.required_checks`; a missing list is the empty list. The project template
  has the line with an empty list and a comment, so the setup command can fill it.
- `services/github_settings.py`:
  - `project_checks(names)` drops the harness's own checks and repeats from a list (AC3).
  - The doctor adds one check, "project checks": missing when the list is empty (AC2, AC3), missing
    when listed checks are not required, all named in one line (AC4, AC5), not checked when the rules
    cannot be read (AC6). The empty-list case needs no GitHub read, so it is reported even then.
  - `found_check_names` reads the check names on the default branch's latest commit, minus the
    harness's own, as the default the setup command offers (AC7).
  - `wanted_ruleset` and `planned_changes` take the project's checks. The ruleset asks for the
    harness's checks, the project's, and every check the existing ruleset by that name already
    asks for (AC10). The change counts as done only when all of them are required.
- `cli/setup.py`: a `--checks` flag and a question for it (AC7, AC8). "none" means no check; the
  command then says the health check fails until one is named (AC9). `services/setup_files.py`
  writes the answer into the settings file.
- `docs/setup-guide.md` and the changelog say what an owner does (AC11, AC12).

## Choices to know

- The GitHub part reads the checks from the settings file after it is written, not from the
  answers, so a settings file that already existed (and is kept as it is) is the one that counts.
  When the owner's answer differs from that file, the command says what to add to the file.
- The setup command's default comes from check runs only. A check that reports as a commit status
  is not found; the owner types its name.
- The health check cannot tell whether a named check runs the suite (out of scope in the spec).
- Existing tests that ran the setup command or the doctor now name a check, since an empty list
  fails by design.
