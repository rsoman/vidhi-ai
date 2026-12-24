# Plan 061: Every issue can be read by someone who saw none of the discussion

For `specs/061-every-issue-can-be-read-by-a-new-reader.md` (#241).

## The problem

The same kind of information reaches an issue by five roads: the interview in the terminal, the
interview on GitHub, the gap report, a finding put off, and a report item raised. Each road writes
its own shape. For example, `/defer R5` today gives an issue titled `R5 from PR #256: ...` whose
body is the reviewer's evidence, written for someone who has the diff open.

## How it works

One definition of an issue's parts. Roads where a writer is present are checked against it. Roads
where code builds the issue fill it from words the writer gave earlier.

```mermaid
flowchart LR
  I[Interview draft<br/>terminal or GitHub] --> C{All parts there,<br/>in order, short enough?}
  G[Gap report issue] --> C
  C -- no --> B[Say every problem;<br/>the writer tries again]
  C -- yes --> N[Issue created]
  R[Review finding or<br/>report item, with plain words] --> F[Fill the parts;<br/>unknown ones say Not written] --> N
```

1. The product owner writes a draft. Before it is shown or created, the harness reads its headings
   and counts the words before "Technical notes".
2. A reviewer writing a finding also writes a plain title and five short sentences: in short, what
   happens, why it matters, what should happen, done when. They are stored with the finding.
3. `/defer` or `/raise` puts those sentences into the parts. The evidence goes to "Technical notes".

## Approaches

**For the put-off and raised issues:**

| Approach | For | Against |
|---|---|---|
| A. The reviewer writes the plain words with the finding | No extra run; written by whoever saw the problem | Every finding costs some words, also the ones fixed at once |
| B. A Claude run writes the issue when it is put off | Words only when needed; better text | Uses your subscription at each `/defer`; `/defer` can then fail or wait |
| C. Code rearranges the evidence | No cost | Cannot make everyday words; fails the goal |

**For checking a draft:**

| Approach | For | Against |
|---|---|---|
| A. The draft stays Markdown; the harness reads the headings | No change to the draft file or the create command; the owner reads what is checked | A heading typed differently is a miss |
| B. The draft file holds each part as a field and code writes the Markdown | Nothing to misread | Changes the draft format, the terminal command and the comment that is read back on `/create` |

## The choice

A for both. You give up the better text of a dedicated run, and you pay a few words per finding. In
return `/defer` stays instant and cannot fail for a new reason, and the draft format and `/create`
are untouched.

## Design

- **Named parts** (`core`, new): reads the headings of a Markdown text and says which named parts are
  missing, empty, extra or out of order. It knows nothing about issues. Plan 062 uses it too, so
  this check is written once.
- **Issue shape** (`core`, new): the list of parts, the word limit, the check of a draft and the
  writing of a body from plain words. The only place that knows what an issue looks like.
- **The two doors** (the GitHub draft check and `harness-issue create`) ask the issue shape. They
  hold no rules of their own.
- **`harness-issue create`** today does two jobs: it creates, and it notes the issue for the
  terminal interview, and it refuses to run outside that interview. The two are separated: it checks
  and creates in any team run, and notes only when the interview asks. Onboarding then uses it, and
  the guard refuses creating an issue any other way in an onboarding run, as it already does in the
  interview.
- **Findings** gain one optional group of plain words. Nothing else about a finding changes.

A new part, or a new road to an issue, changes one place.

## What could break it

| Change | What breaks | How likely, and known from | Answer |
|---|---|---|---|
| A project keeps its old issue forms | A person's issue has the old parts; team drafts follow the new ones | Likely, forms are copied once (spec 003) | Accepted: the spec leaves hand-written issues alone; release notes say so |
| Issues in another language | English headings and word count stop fitting | Unlikely, one owner, English | Accepted; the names are in one list |
| A new kind of issue needs other parts (an epic) | The single list is too narrow | Possible | The check takes the list as input, so a second list is added beside it |
| Reviewers skip the plain words | Put-off issues fill with "Not written" | Likely at first; skills are instructions, not checks | Accepted for this release: a missing word must not lose a finding. The count shows in the issues |
| The findings list grows too big for one GitHub comment (65,536 characters, closed findings included, no check today) | Saving a round's findings fails | Possible on a long PR; the plain words add several hundred characters each | Each word is cut to a limit, and when the list would not fit, closed findings lose their plain words first. Long evidence alone can still overflow, as today |
| An older harness version reads a list with the new words | It cannot read the findings at all | Only when one project runs two versions, which the guide forbids | The key is left out when empty; release note says to move everything together |

## Changes

Two stacked PRs.

PR 1, drafts: new `core/named_parts.py` and `core/issue_shape.py`; `core/interview_draft.py` and
`cli/issue.py` call it; `cli/issue.py` runs without the interview's note; the guard
refuses other ways of creating an issue in onboarding; `skills/issue`, `skills/onboard`, the
product owner's writing rules; the two
issue forms in `project-template/`; product and system pages; release note.

PR 2, put off and raised: `core/ledger.py` (the optional words), the review, QA, bug-check and
architecture review skills, `core/architecture_report.py`, `services/defer_finding.py`,
`services/architecture_raise.py`.

## Promises

1. One list defines the parts; every road uses it.
2. A draft or gap-report issue with a missing, empty, extra or misplaced part, or over 300 words, is not created, and
   all problems are named at once.
3. The decisions lists stay, and do not count toward the 300 words.
4. A put-off or raised issue is always created, with "Not written" for what nobody wrote.
5. Old findings and old reports still load.

## Tests

- AC1, Promise 1: a body from the shape has the parts in order.
- AC2: each of the five roads gives those parts; a direct issue command in onboarding is refused.
- AC3, Promise 3: an interview draft with both lists passes and they are not counted.
- AC4, Promise 2: each fault alone and all together; 300 and 301 words.
- AC5: on GitHub, one comment and no `/create` offer; in the terminal, nothing is created.
- AC6: the writing rules hold the three points.
- AC7: the forms offer the parts.
- AC8, Promise 4, Promise 5: a finding and a report without plain words.
