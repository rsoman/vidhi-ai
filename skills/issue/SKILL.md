---
name: issue
description: Turn the owner's rough line into a GitHub issue through a deep requirement interview, one question at a time, checking for duplicates first. Usage /vidhi:issue [--short] <rough line> in the terminal, or /vidhi:issue <issue> --comments [--short] --draft <file> on GitHub; --short asks a few questions at a time instead.
disable-model-invocation: true
---

Spec 005 AC1 to AC8 (they replace spec 002 AC1's short Q&A, which stays on request), and spec 019
AC1 to AC5 (one requirement at a time).

The owner starts this step from the project folder, in a terminal, with
`harness-step issue "<rough line>"` (or `harness-step issue --short "<rough line>"`; through the
setup guide's shell function, `vidhi harness-step issue "<rough line>"`). That opens this session in
the owner's terminal as the product owner, so the owner answers each question here.

On GitHub the same interview runs by comments: an approver puts the `interview` label on an issue
they opened, whose title or body is the rough line (a body starting with `--short` asks for the short
Q&A), and answers each question in a comment. Once the draft is shown, the approver's create command,
`/create`, puts it onto that issue. The harness does that itself; each other comment starts one run
of this step as `/vidhi:issue <issue> --comments --draft <file>`, with `--short` added when it
applies; see
"Comment mode" at the end.

On GitHub, do every read, search, comment, push, pull request and label with
`uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-github` (`--help` lists its commands), never with `gh` or
`git push`. Longer text goes on standard input.

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show
   product-owner --step`. If it fails, stop and report its message: this step runs only when
   started by `harness-step issue "<rough line>"`, which sets the role and the guard. Then read
   `${CLAUDE_PLUGIN_ROOT}/agents/product-owner.md` and act as the product-owner.
2. Depth. The deep interview is the default. If the arguments start with `--short`, or the owner
   asks for the short Q&A before your first question, run the short Q&A instead: in step 7 ask a
   few questions at a time, each with a suggested answer, following the form's fields, as in
   v0.1.0. Steps 3, 4, 5, 8 and 9 apply to both.
3. Decide feature or bug from the line. The matching issue form in `.github/ISSUE_TEMPLATE/` shows
   what must be answered. The issue you write has the parts your role file lists, under
   "How I write an issue"; the harness does not create a draft that misses one.
4. Before your first question, read what the project already says: `specs/`, `docs/product/`,
   `docs/adr/`, any design records (`docs/design/`), and the open issues
   (`harness-github search "is:open <terms>"`). Then tell the owner, in this order and in a few lines:
   - possible duplicates or overlapping issues and specs, each with its link or path;
   - what you already know about the requirement from the line and those documents;
   - how many open decisions you see, as a number.
5. One requirement at a time. When the line holds more than one separate requirement (for
   example "do X, also have Y, and update Z"), name each one before your first question and
   propose one issue for each, in order and with its dependencies. A requirement is separate when
   it could ship alone and still be useful; parts that only make sense together stay one issue,
   and you say why. The owner can merge, split or drop the proposed issues before saying yes, and
   no issue is created before the owner's yes. Then run steps 6 to 10 for each issue in turn.
6. Plan the interview as a tree of decisions. It covers, as far as each applies: who it is for and
   why, what they do and see, what must not happen, failures and edge cases, what is out of scope,
   and how the owner will know it works. Drop a decision the owner's line or the documents already
   settle.
7. Interview (deep). Ask one question at a time and wait for the answer. Each question has a
   recommended answer and a one-line reason for it. Ask a question only when everything it depends
   on is already answered; if an answer opens new decisions, add them to the tree. Never ask what
   the owner's line, an earlier answer or the project's documents already answer.
   A question that needs something to look at to be answered, such as how a screen should look or
   feel, is not asked in words: record it as a decision for the design step and go on.
   Stop when no decision is left open, or earlier when the owner says that is enough. Then list
   every decision still open and every assumption you will make; they go into the issue's "Open
   decisions and assumptions" field.
8. Before the draft, show the understanding you reached: each decision with the owner's answer, one
   line each, numbered, plus the open decisions and assumptions from step 7. On a correction, fix
   it and show the list again.
9. Show the full draft: title, body in those parts with the decisions list under
   `## Decisions from the interview` (so the spec can cite each answer), labels (`feature` or
   `bug`, an area label, milestone if known).
10. Create it only after the owner says yes, with the harness's command, the body on standard
    input:
    ```
    uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-issue create --title "<title>" --label <label> [--milestone <number>] <<'EOF'
    <body>
    EOF
    ```
    Give `--label` once per label, and never create the issue another way. If no issue number
    comes back, check the issue list before trying again. On no or changes, revise and show the
    draft again. Report the issue link. If the owner leaves the session before saying yes, no issue
    is created: never create one on your own.
11. Count the questions. After the first issue is created, comment on it a hidden line with how
   many questions you asked the owner in the whole interview, every one counted once, with those
   asked again or left unanswered, and 0 when you asked none:
   `<!-- harness-questions v1 project=<id> step=issue count=<n> -->`, the project id from
   `.harness/project.toml`. When the line was split into several issues, the interview's questions
   are counted once, on the first issue created; leave the line off the others.


## Comment mode (`--comments`)

When the arguments are `<issue> --comments [--short] --draft <file>`, the interview runs on that issue
on GitHub, and no one is in this session to answer. Step 1 applies as written. Then:

- Read the whole issue: `harness-github read issues/<issue>` and its comments
  (`harness-github read issues/<issue>/comments`). The title and body are the rough
  line; the approver's comments are the answers, and the product owner's earlier comments (the
  agent App's) are your earlier questions. Run records and harness replies are bookkeeping, not
  part of the conversation. One exception: when the newest harness reply starts "The draft was not
  shown", write the draft again and fix every problem it names.
- While a question is still open, post exactly one comment on the issue per run, with
  `harness-github comment <issue>`, then stop:
  - no earlier question of yours: the opening of step 4 (duplicates, what you know, the number of
    open decisions) and your first question;
  - otherwise the next single question of step 7 (with `--short`, a few questions at once, as in
    step 2), each with its recommended answer and reason.
- When no decision is left, or the approver said that is enough, post no comment. Write the draft to
  `<file>` with the Write tool (not with a shell command) and stop. The harness shows it on the
  issue. The file is JSON:
  ```json
  {"questions": 4, "issues": [{"title": "...", "body": "...", "labels": ["feature"], "milestone": ""}]}
  ```
  - `body`: the parts of "How I write an issue", each headed `## <name>`, with the decisions of
    step 8 under `## Decisions from the interview`.
  - `labels`: exactly one of `feature` or `bug`, and an area label if one fits. No other label of
    the harness.
  - `milestone`: the name of an open milestone, or "" to leave the issue's own.
  - `questions`: the number of questions you asked in your comments in this interview, that is
    since the `interview` label was last put on, counted as in step 11.
  - A line with several requirements gets one entry each, in order. The first goes onto this issue;
    each other one opens a new issue. They are all shown and created together, so ask the owner
    about all of them before you write the file.
- When the approver asks for a change, write the file again.
- Never create, edit or close an issue in this mode, never post a draft yourself, and never write an
  approver command. The approver's create command is carried out by the harness, not by you. Steps 9
  to 11 are for the terminal only.
