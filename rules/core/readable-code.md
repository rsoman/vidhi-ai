# Readable code

Applies to every language and every file the team writes or reviews (the owner's rule of
2026-12-07). **B** = blocking.

- **B** Every function, method and class has a docstring or comment that says what it does and
  why it exists.
- **B** A non-trivial one also says how, step by step.
- **B** Tricky lines get their own comment: a regular expression, a bit of arithmetic, an
  ordering that matters, a workaround.
- **B** Anyone, person or AI, must be able to understand the code without asking an AI to explain
  it. A missing or stale explanation is a blocking review finding.
- **B** Comments explain why and how, never restate the code.
- **B** Explain in plain words, not by reference. No spec, acceptance criterion, plan or ADR
  numbers in docstrings or comments (`# spec 003 AC4`): a reader cannot understand code from a
  number. If a rule comes from a decision, say the rule itself. Traceability lives in the test
  tags (`@AC3`), the plan and the PR.
- **B** No dead code, commented-out code or `TODO` without a linked issue.
