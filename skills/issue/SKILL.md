---
name: issue
description: Turn the owner's rough line into a GitHub issue through a deep requirement interview, one question at a time, checking for duplicates first. Usage /vidhi:issue [--short] <rough line> in the terminal, or /vidhi:issue <issue> --comments [--short|--create] on GitHub; --short asks a few questions at a time instead.
disable-model-invocation: true
---

Spec 005 AC1 to AC8 (they replace spec 002 AC1's short Q&A, which stays on request), and spec 019
AC1 to AC5 (one requirement at a time).

The owner starts this step from the project folder, in a terminal, with
`harness-step issue "<rough line>"` (or `harness-step issue --short "<rough line>"`; through the
setup guide's shell function, `vidhi harness-step issue "<rough line>"`). That opens this session in
the owner's terminal as the product owner, so the owner answers each question here.

On GitHub the same interview runs by comments: an approver puts the `interview` label on an issue
whose title or body is the rough line (a body starting with `--short` asks for the short Q&A), and
answers each question in a comment. The approver comments the create command, `/create` with its
slash, once the draft is shown. Each event starts one run of this step as
`/vidhi:issue <issue> --comments`, with `--short` or `--create` added when they apply; see
"Comment mode" at the end.

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show
   product-owner --step`. If it fails, stop and report its message: this step runs only when
   started by `harness-step issue "<rough line>"`, which sets the role and the guard. Then read
   `${CLAUDE_PLUGIN_ROOT}/agents/product-owner.md` and act as the product-owner.
2. Depth. The deep interview is the default. If the arguments start with `--short`, or the owner
   asks for the short Q&A before your first question, run the short Q&A instead: in step 7 ask a
   few questions at a time, each with a suggested answer, following the form's fields, as in
   v0.1.0. Steps 3, 4, 5, 8 and 9 apply to both.
3. Decide feature or bug from the line. The matching issue form in `.github/ISSUE_TEMPLATE/` lists
   the fields; the required ones must all be answered.
4. Before your first question, read what the project already says: `specs/`, `docs/product/`,
   `docs/adr/`, any design records (`docs/design/`), and the open issues
   (`gh api -X GET search/issues -f q='repo:<repository> is:open <terms>'`, the repository from
   `.harness/project.toml`). Then tell the owner, in this order and in a few lines:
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
9. Show the full draft: title, body in the form's layout with the decisions list in its
   "Decisions from the interview" field (so the spec can cite each answer), labels (`feature` or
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

When the arguments are `<issue> --comments`, the interview runs on that issue on GitHub, and no one
is in this session to answer. Step 1 applies as written. Then:

- Read the whole issue: `gh api repos/<repository>/issues/<issue>` and its comments
  (`gh api repos/<repository>/issues/<issue>/comments --paginate`). The title and body are the rough
  line; the approver's comments are the answers, and the product owner's earlier comments (the
  agent App's) are your earlier questions. Run records and harness replies are bookkeeping, not
  part of the conversation.
- Post exactly one comment on the issue per run, with `gh api repos/<repository>/issues/<issue>/comments
  -f body=...`, then stop. Which one, from where the conversation stands:
  - no earlier question of yours: the opening of step 4 (duplicates, what you know, the number of
    open decisions) and your first question;
  - otherwise the next single question of step 7 (with `--short`, a few questions at once, as in
    step 2), each with its recommended answer and reason;
  - when no decision is left, or the approver said that is enough: the decisions of step 8 and the
    full draft of step 9 in one comment, ending with the hidden line
    `<!-- harness-interview-draft v1 project=<id> -->`, the project id from `.harness/project.toml`.
    Only a comment with this line counts as the draft. Say that the approver creates the issue
    with the create command, and write the command's name without its slash (the guard blocks a
    role from writing any approver command).
- With `--create`: create the issue from your latest draft exactly as shown, in the form's layout
  (`gh api repos/<repository>/issues -f title=... -f body=...`), then comment the new issue's link on the interview issue and close
  it (`gh api -X PATCH repos/<repository>/issues/<issue> -f state=closed`). Then, as step 11,
  comment the hidden questions line on the new issue (the first one only, when you create several),
  with the number of questions you asked in your comments on the interview issue. Never create an
  issue without `--create`, and never write the create command yourself.
