---
name: architecture-review
description: Review the whole codebase against the project's architecture page, rules and accepted decision records, and write one ranked report. Usage /vidhi:architecture-review <issue>.
disable-model-invocation: true
---

The report issue is the issue number you were given. It is already open and says how many source
files there are, where the architecture page is and which earlier report to compare with.

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show
   lead-engineer --step`. If it fails, stop and report its message: this step runs only inside
   `harness-step` or the architecture review workflow, which set the role and the guard. Then read
   `${CLAUDE_PLUGIN_ROOT}/agents/lead-engineer.md` and act as the lead-engineer. You change no file,
   branch or setting.
2. Read the report issue (`gh api repos/<repository>/issues/<issue>`). Run
   `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-architecture-review files` for the exact list of
   source files you must read. Read the architecture page it names, the architecture rule you loaded,
   the stack rules and every accepted decision record under `docs/adr/`.
3. While you read, also look for code that fails late or says little: a check done after the work
   it should guard, settings read in the middle of a run, an error that does not say what failed,
   where and what to do. The architecture rule's fail early point is a finding when broken, with
   the place and the evidence. Read the source files. If there are too many to read in one run, read the ones that matter most
   for the layers and say exactly which you did not read (step 6, Coverage). Never say you read
   everything when you did not.
4. Read what the project's own checks said on the default branch: the check runs of its latest
   commit (`gh api repos/<repository>/commits/<sha>/check-runs`). Report them; do not repeat what a
   tool already reports line by line. If you cannot read them, say so in the Checks section.
5. If an earlier report is named in the issue, read it. For each of its findings, decide whether it
   is fixed or still open.
6. Write the report in this exact shape (headings, then fields), as plain Markdown with no
   backticks, no `$(` and no approver command such as a slash word anywhere in it:

   - `## Verdict`: one or two sentences. Is the codebase sound, and if not, the single biggest
     problem.
   - `## Coverage`: `Read N of M source files.` with M the count from the issue. When N is less than
     M add a line `Not read: path, path` naming every file you did not read.
   - `## Checks`: what the project's own checks reported (layer direction, sizes, complexity).
   - `## Parts`: a table with the columns Part, Purpose, Layer, Mixed. One row per module or folder:
     what it is for in plain words, the layer it belongs to, and `yes` or `no` for whether it mixes
     layers.
   - `## Findings`: `### A1: title`, `### A2: title`, and so on, biggest first. Each has these lines:
     `- Impact: high|medium|low`, `- Files: ...`, `- Breaks: the rule or decision record it breaks`,
     `- Evidence: a count, an import, a duplicated passage (a finding with no evidence is dropped)`,
     `- Confidence: high|medium|low`, `- Cost: S|M|L and a few words`,
     `- Status: new` (or `still open (was #<report> A<n>)` when an earlier report had it).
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
