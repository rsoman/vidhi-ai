# Readable code

Applies to every language and every file the team writes or reviews (the owner's rules of
2026-12-07, made simpler on 2026-12-21). **B** = blocking, **N** = non-blocking.

- **B** Write simple code, without over-engineering. A reader should follow it without needing a
  long comment. If code needs a long explanation, make the code simpler instead.
- **B** Every function and class follows a plain flow: get the inputs, check them if needed, do
  the work, check the result if needed, return it. Handle errors along the way.
- **B** Use simple, clear names for variables and functions, so the name says what it holds or
  does.
- **B** Every function, method and class has a short docstring (one line where possible) that
  says what it does in plain words. Comments are the exception: add one only where a line is not
  obvious, such as a regular expression, a bit of arithmetic, an order that matters or a
  workaround.
- **B** Write comments without jargon, so that a non-technical person can follow what happens.
  Never restate the code.
- **B** Explain in plain words, not by reference. No spec, acceptance criterion, plan or ADR
  numbers in docstrings or comments (`# spec 003 AC4`): a reader cannot understand code from a
  number. If a rule comes from a decision, say the rule itself. Traceability lives in the test
  tags (`@AC3`), the plan and the PR.
- **B** A missing, stale or misleading docstring is a blocking review finding.
- **B** No dead code, commented-out code or `TODO` without a linked issue.
