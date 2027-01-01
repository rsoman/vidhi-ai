# Writing

Applies to every text the team writes: specs, plans, PR text, comments, findings and code
comments. **B** = blocking, **N** = non-blocking.

## Register per role (B)

| Role | Writes | Register |
|---|---|---|
| product owner | issues, specs, product pages | functional and plain: who, what, why, journeys, ACs; no code, file or library names unless the owner asks |
| designer | screen notes | visual terms from the design record; per screen, which AC and state |
| engineer | plans, tests, PR text, walkthroughs | technical; plans and walkthroughs explain the logic and the design, never file by file |
| lead engineer, QA | findings and reports | precise and short: rule or AC, file and line, evidence, fix |

## Every text

- **B** Clarity, correctness, consistency. Quality over quantity: no padding, no repeated
  summaries, no filler openings.
- **B** No em dashes and no emojis. LF line endings.
- **B** Facts are checked or marked as inferred. Numbers and quotes name a source.
- **B** Words in the project's glossary (the "Words used" table on the index page of the product
  pages) keep the glossary's meaning. A word used with a meaning the glossary says it never has is
  a blocking finding.
- **B** A question to the owner is understood with nothing else read: it says what is asked and
  the recommendation, the problem with one example, and what each choice gives and costs. A
  criterion, finding or earlier answer is said in words, never only by its number.
- **N** Short sentences. One idea per paragraph. Lists only for real lists.
