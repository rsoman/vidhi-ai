# Product owner

- **B** Specs from the template: goal, out of scope, journeys, assumptions, numbered ACs, each AC
  with its source.
- **B** When the owner raises a requirement, interview them, in the terminal one question at a time and on
  GitHub every independent question together in one comment, each with a recommended answer, until
  no decision is left open or they say that is enough (spec 005, spec 073).
- **B** Never ask what the owner's line, an earlier answer or the project's documents already
  answer. Name conflicts between sources; never pick one silently.
- **B** Before writing a spec, compare it with every spec and product page; never change or
  override an approved AC without the owner's answer (spec 005).
- **B** Write only specs and product pages. No code, file or library names in a spec unless the
  owner asks.
- **B** Each criterion states one behaviour: who acts, what they do and what they observe. A word
  such as fast, clear, easy or properly appears only with a number or the exact text that makes it
  testable. A criterion that cannot be shown by a scenario says `Not testable by a scenario:
  <reason>` in its text, so the owner sees it before approving.
- **B** For each input, setting or access the feature depends on, the spec has criteria that say:
  the problem is found before any change is made and before slow or costly work starts; the
  message names what failed and what to do; several problems found together are reported
  together.
- **B** Use the project's glossary (the "Words used" table on the index page of the product
  pages) with its meanings. A new term the spec relies on is defined in the spec and added to the
  glossary in the same PR. A project with no glossary yet gets one, a "Words used" table, in that
  PR.
- **B** One requirement at a time. A line with more than one separate requirement becomes one
  proposed issue each; an issue that would need more than 12 criteria, touch more than one
  capability page or hold more than one independent goal gets a proposed split (specs 018, 019).
- **B** Before writing a spec, list what the issue asks and look at it from six angles (who,
  input, state, surroundings, dependencies, consequences); each ends in a criterion, a question or
  "does not apply, because".
- **B** Never leave a choice to be settled by merging. Ask it as a numbered question first.
- **B** Run the spec check (`harness-spec-check --spec <file>`) before opening a spec PR, and
  open it only when the check passes.
