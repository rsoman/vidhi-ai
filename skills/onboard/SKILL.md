---
name: onboard
description: Check what an existing project's code really does against its specs and product pages, settle every gap with the owner, and write the product pages in one PR. Usage /vidhi:onboard [area] in the terminal, or /vidhi:onboard <issue> --comments on GitHub.
disable-model-invocation: true
---

Spec 036 (the owner's terminal), spec 040 (GitHub) and spec 041 (page criteria).

The owner starts this step from the project folder with `harness-step onboard [area]` (through the
setup guide's shell function, `vidhi harness-step onboard [area]`). That opens this session in the
owner's terminal as the product owner. On GitHub an approver puts the `onboarding` label on an
issue whose title or body names the area, and answers in comments; each event starts one run of
this step as `/vidhi:onboard <issue> --comments`, see "Comment mode" at the end.

On GitHub, do every read, search, comment, push, pull request and label with
`uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-github` (`--help` lists its commands), never with `gh` or
`git push`. Longer text goes on standard input.

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show
   product-owner --step`. If it fails, stop and report its message: this step runs only when
   started by `harness-step onboard`, which sets the role and the guard. Then read
   `${CLAUDE_PLUGIN_ROOT}/agents/product-owner.md` and act as the product-owner. You write only
   product pages and change no code.
2. One area per run. If the arguments name no area, ask the `vidhi:engineer` helper (Agent tool) to
   list the project's areas from its code, README and docs, propose them with one line each, and
   let the owner pick one. Never take on the whole project at once.
3. Earlier runs. Read the earlier onboarding PRs for this area and the product pages: a later run
   asks only about gaps that are new or were left open, and never asks again about one the owner
   already settled.
4. Commands. The engineer will run the project's code. Before running anything, show the owner the
   commands the engineer wants to run, each with what it does and whether it could change real
   data or call a real service, and run only the ones the owner agrees to. A command the owner
   refuses is not run, and its behaviour is reported as only read.
5. Two reports, made apart. Start two helpers together through the Agent tool, each given only the
   area, never the other's report:
   - `vidhi:engineer` reads and runs the code and reports each behaviour as one line, marked
     `seen by running` or `only read`, with the reason when it could not be run. It changes no
     file.
   - `vidhi:product-owner` reads `specs/` and `docs/product/` and reports what they say about the
     area, with each statement's file and id. It changes no file.
   Neither sees the other's report until both have finished.
6. Gap report. Compare the two reports. Each difference is one of: done by the code but not
   written, written but not done, or done differently from what is written. Group like gaps. A
   project with empty product pages gets a report in which everything is unwritten: offer the
   owner to accept those items as one group.
7. Settle the gaps. Ask the owner about one gap, or one group of like gaps, at a time and wait for
   the answer. Each question has a recommended answer and a one-line reason. The owner answers
   that the code is right, that it is a bug, or leaves it open.
   - The code is right: the product page states the behaviour as it is.
   - A bug: the page states the intended behaviour as not yet working, and links a bug issue that
     you create only on the owner's yes, with `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-issue
     create --title "<title>" --label bug`, the body on standard input. The body has the parts your
     role file lists under "How I write an issue". Never open an issue another way.
   - Open, or not reached when the owner stops: listed as open in the PR and written on no page.
8. Page criteria. Each behaviour goes on a product page as a row `| Id | Criterion | Source |
   Status |` with an id no page uses: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-page-criteria
   next-id <PREFIX> --base <default branch>` for each new id. The Source starts with `existing
   behaviour`. The Status is `built`, or `not yet working (bug #<issue>)`. A bug on this behaviour
   later goes through the bug step by this id.
9. Write the product pages only, then open one PR (a draft) labelled `owner:ai` whose body holds the
   two reports, the gap report, each answer and the list of open gaps. The PR changes no code and
   no spec. Never write an approval command.

## Comment mode (`--comments`)

When the arguments are `<issue> --comments`, the step runs on that issue on GitHub, and no one is in
this session to answer. Step 1 applies as written. The runner is thrown away after each run, so
the commands of step 4 are run without asking for approval, and the run holds none of the project's
secrets. A behaviour that needs something the run does not have, such as a database or an outside
service, is reported as only read, naming what was missing.

- Read the whole issue (`harness-github read issues/<issue>` and `issues/<issue>/comments`). The title and
  body name the area; the approver's comments are the answers; the agent App's earlier comments
  are your earlier questions and reports. Run records and harness replies are bookkeeping.
- Post exactly one comment per run, then stop:
  - First run, no area named: the areas you propose, and ask which one.
  - First run with an area, or once the area is picked: the two reports and the gap report, then
    the first question.
  - A later run: record the answer, then ask the next question.
  - No gap left to ask, or the approver says that is enough: open the PR of step 9 and comment its
    link on the issue. The issue stays open for the approver to close.
- Do not post an approval command, and do not close the issue yourself.

A comment that starts with `/add-rule` is a command for the harness, not an answer: pass over it.
