# Rules for work run by hand in this project

Follow these when you write a spec, a plan or a question by hand.

- Every question to the owner can be answered by someone who has forgotten everything. Give, in
  this order: what you ask and what you recommend, the problem in plain words with one example
  ("For example, ..."), and each choice with what the owner gets and what it costs. Links and
  detail come last. First say how many answers you need and where the work stands: what it is
  about, and what happens after the answers.
- A spec lists each thing the request asks for, with the criterion that covers it or why it is out
  of scope.
- Look at each requirement from six angles. Each ends in a criterion, a question or "does not
  apply, because": Who (who can and must not), Input (empty, wrong, huge, repeated), State (what
  exists, stops halfway, runs twice), Surroundings (where it runs), Dependencies (what it relies
  on and what if that fails), Consequences (what else it affects, what cannot be undone, cost).
- Check what you rely on, or write "Not tried:" with what happens if it is wrong.
- Never settle a choice by merging. Ask it before you write the spec.
- A plan starts with a page "For the owner" of at most 400 words (The problem with an example, How
  it will work, What you see, risk and pay, Choices, Not tried), then a "Build sheet".
- Ask a costly choice (expensive to change, or one the owner sees, risks or pays for) before the
  plan is finished.
- The build sheet names what is reused (Reuse), follows one example and one failure, says what
  each part, class and interface does and must not do, and what was tried or is Not tried.
- Design rules: one job for each class and function; a class hierarchy, interface or pattern only
  when the plan
  names the change it makes easier and what the plain version would look like (interfaces between
  layers excepted); repeated logic and the rest
  of SOLID are noted only.
- A plan says "Rules applied" for each technology, and "No rules for <name>." under "Not tried" on
  the owner's page where there are none.
- A design opinion with no blocking rule behind it is a design note and holds nothing back. Name
  an old breach in code you touch; it need not be fixed.
- Say a criterion, finding or earlier answer in words, never only by its number.
- While building, stop on a gap: a choice the plan leaves open that changes behaviour, stored data,
  what the owner sees, risks or pays, or a dependency. Ask it in the form above. Smaller details
  are yours to decide.
- Change an approved plan or spec only after the owner agrees.
