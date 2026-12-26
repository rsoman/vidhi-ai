---
name: architecture-review
description: Review the whole codebase against the project's architecture page, rules and accepted decision records, and write one ranked report. Usage /vidhi:architecture-review <issue>.
disable-model-invocation: true
---

The report issue is the issue number you were given. It is already open and says how many source
files there are, where the architecture page is and which earlier report to compare with.

On GitHub, do every read, search, comment, push, pull request and label with
`uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-github` (`--help` lists its commands), never with `gh` or
`git push`. Longer text goes on standard input.

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show
   lead-engineer --step`. If it fails, stop and report its message: this step runs only inside
   `harness-step` or the architecture review workflow, which set the role and the guard. Then read
   `${CLAUDE_PLUGIN_ROOT}/agents/lead-engineer.md` and act as the lead-engineer. You change no file,
   branch or setting.
2. Read the report issue (`harness-github read issues/<issue>`). Run
   `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-architecture-review files` for the exact list of
   source files you must read. Read the architecture page it names, the architecture rule you loaded,
   the stack rules and every accepted decision record under `docs/adr/`.
3. Split the source files into groups of at most 15 files, keeping the files of one folder
   together where they fit, and hand each group to a helper: the `vidhi:architecture-reader`
   agent, through the Agent tool. Start the helpers together, several in one message. Give each
   helper its list of files, the path of the architecture page, the layers and what each may
   import (from the architecture rule), and what to look for: code in the wrong layer, an import
   against the layer direction, the same code copied in several places, and code that fails late
   or says little (a check done after the work it should guard, settings read in the middle of a
   run, an error that does not say what failed, where and what to do). The architecture rule's
   fail early point is a finding when broken, with the place and the evidence. Each helper returns
   notes with evidence and a `Files read:` line. Helpers do not write the report, and they change
   nothing.
   A file counts as read only when a helper names it under `Files read:` or you read it yourself.
   When a helper did not finish, or leaves a file of its group off its list, those files
   count as not read, unless you read them yourself. Never say you read a file that no one read.
4. Read what the project's own checks said on the default branch: the check runs of its latest
   commit (`harness-github read commits/<sha>/check-runs`). Report them; do not repeat what a
   tool already reports line by line. If you cannot read them, say so in the Checks section.
5. If an earlier report is named in the issue, read it. For each of its findings, decide whether it
   is fixed or still open.
6. Write the report from the helpers' notes and your own reading in step 2, in this exact shape
   (headings, then fields), as plain Markdown with no backticks, no `$(` and no approver command
   such as a slash word anywhere in it:

   - `## Verdict`: one or two sentences, at most 400 characters. Is the codebase sound, and if
     not, the single biggest problem. Detail goes in the findings.
   - `## Coverage`: `Read N of M source files.` with M the count from the issue, then one line
     `Files read: all` when N is M, or `Files read: path, path` naming exactly the N files read,
     comma separated, nothing else on the line. The harness lists the files not read itself.
   - `## Checks`: what the project's own checks reported (layer direction, sizes, complexity).
   - `## Parts`: a table with the columns Part, Purpose, Layer, Mixed. One row per module or folder:
     what it is for in plain words, the layer it belongs to, and whether it mixes layers. Mixed
     holds only yes or no; any explanation goes in Purpose. For example:
     `| src/billing/ | Works out invoices | services | no |`
   - `## Findings`: `### A1: title`, `### A2: title`, and so on, biggest first. Each has these lines:
     `- Impact: high|medium|low`, `- Files: ...`, `- Breaks: the rule or decision record it breaks`,
     `- Evidence: a count, an import, a duplicated passage (a finding with no evidence is dropped)`,
     `- Confidence: high|medium|low`, `- Cost: S|M|L and a few words`,
     `- Status: new` (or `still open (was #<report> A<n>)` when an earlier report had it).
     Then what a person who has never seen the code can read, used if it is raised as an issue:
     `- Title: ...`, `- In short: ...`, `- What happens today: ...`, `- Why it matters: ...`,
     `- What should happen: ...`, `- Done when: ...`, each one or two plain sentences.
     Impact never rises down the list.
   - `## Keep`: one to five bullets on what the codebase does well that the fixes should keep.
   - `## Since the last review` (only when an earlier report exists): one line per earlier finding,
     `- A1: fixed` or `- A1: still open`.
   - When the project has no architecture page: the first finding is titled `Missing architecture
     page`, and `## Draft architecture page` holds a draft written from what the code does today.
7. Post the report with the harness, never with `gh issue comment`:
   `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-architecture-review draft <issue>` with the report
   text on standard input. The harness checks it and turns it into the issue's report; if it is
   incomplete the review is marked as not finished, so check your own report against step 6 first.
8. The report advises. Do not say a merge or a release should wait.
