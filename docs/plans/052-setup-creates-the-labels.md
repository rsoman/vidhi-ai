# Plan 052: Setup creates the labels the harness uses, technical design

Technical plan for `specs/052-setup-creates-the-labels.md`.

## How this can fail

**How it can fail**

- A label is added to the code later and nobody adds it to the list, so the same gap comes back. A
  test therefore collects every label named in the code, the workflows and the team's instructions,
  and compares it with the list both ways.
- The harness says that the guard did not start although it did, and every step stops. This is the
  worst case. It would happen when the guard that runs is older than the harness that starts it. I
  tried this with a small package: after a change to the source files alone, `uvx --from <folder>` still
  ran the old code. So on a computer that works from a vidhi-ai checkout, the guard and the
  `harness-*` commands inside a team run can be older than the checkout today. This plan closes that
  too (promises 9 and 10). A run on GitHub is not affected, because it starts empty each time.
- A repository has more labels than fit on one page of GitHub's answer, and existing ones are taken
  for missing. The list is read page by page.
- GitHub refuses one label and the rest is not tried. Today a change stops at its first refusal, so the
  labels need their own way: try each, then name every refusal.

**Simpler ways**

- Create a missing label when a step needs it. The spec rejected this: the team's token would change
  repository settings.
- Look for the guard's file on disk instead of asking the guard for a sign. Smaller, but Claude Code
  chooses that folder, and a file that is there does not prove that it ran.
- Leave the guard check out, because spec 051 already stops a step with no result. The owner would then
  read "it posted no comment" and not the cause.

## Promises

1. One list in the code holds each harness label with its description. Setup, the health check and the
   guide's table are checked against it.
2. Setup shows one change named `labels`, which lists the missing ones. One yes creates all of them.
3. A label counts as there when a label with the same letters exists, whatever its case. Setup never
   sends a change or a delete for a label.
4. Each missing label is tried, also after a refusal. The refused ones are named with GitHub's reason,
   and setup ends with exit code 1, as for any refused change.
5. When the labels cannot be read, setup creates none and says why, and the health check does not pass.
6. The health check names all missing labels in one line, with `harness-init` as the way to create them.
7. In a team run the guard leaves a sign the first time it is called. No sign after the run means
   that the guard did not start: the run record says `error`, and the message comes before any other
   check of the step.
8. Promise 7 holds for the steps in the owner's terminal too (`issue`, `onboard`).
9. A guard that was installed from older files of the same version is installed again at the start of
   the next session.
10. The `harness-*` commands that the skills start from the plugin folder run that folder's current code.

## Changes

- `core/labels.py` (new): the list of promise 1, and which labels are missing. `core/constants.py`
  keeps the names the code already uses.
- `services/label_settings.py` (new): reads the labels, makes the change for setup and the line for
  the health check. `services/github_settings.py` is over the file limit with a reason on record, so
  it only gets the calls.
- `cli/setup.py`: shows the change and names the refused labels.
- `services/guard_sign.py` (new): sets where the sign goes and checks it. `services/team_env.py` puts
  the place, inside the run's temporary folder, into the run's settings; `cli/hook.py` writes it;
  `services/run_step.py` and `services/interactive_step.py` check it.
- `adapters/launcher.py`: the mark of a finished install also holds a fingerprint of the plugin's
  Python files; another fingerprint means a new install.
- `pyproject.toml`: tells `uv` to build again when a source file changed.
- `docs/setup-guide.md`: the table of labels, and the upgrade note. `docs/system/`, the product rows of
  this spec, CHANGELOG with the upgrade line of AC10.
- No new dependency and no new architecture decision.

## Tests

- AC1, Promise 1: labels in the code, workflows, templates and skills against the list, both ways; the
  guide's table against the list.
- AC2, Promise 2: yes, no and `--yes` on a repository with GitHub's own labels; one question only.
- AC3: each created label has a description that GitHub accepts (100 characters at most).
- AC4, Promise 3: `Ready` and a red `owner:ai` stay, and no change or delete is sent.
- AC5: a second setup changes nothing and says "labels: all there"; a repository with 150 labels.
- AC6, Promise 4: `screens` refused, the others created, exit code 1.
- AC7, Promise 6: two missing labels give the exact line, and the health check fails.
- AC8, Promise 5: GitHub refuses to list the labels, in the health check and in setup.
- AC9, Promise 7, Promise 8: a run in which the guard is never called, for a team step and for a
  terminal step; the hook command itself leaves the sign when it checks a call; a normal run says
  nothing extra.
- Promise 9: a changed source file leads to a new install; an unchanged one does not.
- Promise 10: a small package with the same setting, started twice with a change between, runs the new
  code. The test is skipped where `uv` cannot build a package.
- AC10: the CHANGELOG names the command.

## Risks

- That Claude Code really blocks a team step when the guard's file is missing cannot be tested here.
  The sign makes the harness notice it either way.
- A project on an older plugin with a newer harness gets the message of AC9. The health check already
  asks for one version everywhere.

## Non-behavioural criteria

- [ ] Lint, format, types, import layers and tests pass in CI.
- [ ] At least 80% of changed lines covered.
