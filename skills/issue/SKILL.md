---
name: issue
description: Turn the owner's rough line into a GitHub issue through a deep requirement interview, one question at a time, checking for duplicates first. Usage /vidhi:issue [--short] <rough line>; --short asks a few questions at a time instead.
disable-model-invocation: true
---

Spec 005 AC1 to AC8 (they replace spec 002 AC1's short Q&A, which stays on request).

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show
   product-owner --step`. If it fails, stop and report its message: this step runs only inside
   `harness-step`, which sets the role and the guard. Then read
   `${CLAUDE_PLUGIN_ROOT}/agents/product-owner.md` and act as the product-owner.
2. Depth. The deep interview is the default. If the arguments start with `--short`, or the owner
   asks for the short Q&A before your first question, run the short Q&A instead: in step 6 ask a
   few questions at a time, each with a suggested answer, following the form's fields, as in
   v0.1.0. Steps 3, 4, 7 and 8 apply to both.
3. Decide feature or bug from the line. The matching issue form in `.github/ISSUE_TEMPLATE/` lists
   the fields; the required ones must all be answered.
4. Before your first question, read what the project already says: `specs/`, `docs/product/`,
   `docs/adr/`, any design records (`docs/design/`), and the open issues
   (`gh api -X GET search/issues -f q='repo:<repository> is:open <terms>'`, the repository from
   `.harness/project.toml`). Then tell the owner, in this order and in a few lines:
   - possible duplicates or overlapping issues and specs, each with its link or path;
   - what you already know about the requirement from the line and those documents;
   - how many open decisions you see, as a number.
5. Plan the interview as a tree of decisions. It covers, as far as each applies: who it is for and
   why, what they do and see, what must not happen, failures and edge cases, what is out of scope,
   and how the owner will know it works. Drop a decision the owner's line or the documents already
   settle.
6. Interview (deep). Ask one question at a time and wait for the answer. Each question has a
   recommended answer and a one-line reason for it. Ask a question only when everything it depends
   on is already answered; if an answer opens new decisions, add them to the tree. Never ask what
   the owner's line, an earlier answer or the project's documents already answer.
   A question that needs something to look at to be answered, such as how a screen should look or
   feel, is not asked in words: record it as a decision for the design step and go on.
   Stop when no decision is left open, or earlier when the owner says that is enough. Then list
   every decision still open and every assumption you will make; they go into the issue's "Open
   decisions and assumptions" field.
7. Before the draft, show the understanding you reached: each decision with the owner's answer, one
   line each, numbered, plus the open decisions and assumptions from step 6. On a correction, fix
   it and show the list again.
8. Show the full draft: title, body in the form's layout with the decisions list in its
   "Decisions from the interview" field (so the spec can cite each answer), labels (`feature` or
   `bug`, an area label, milestone if known).
9. Create it only after the owner says yes (`gh api repos/<repository>/issues -f title=... -f
   body=...`). On no or changes, revise and show it again. Report the issue link.
