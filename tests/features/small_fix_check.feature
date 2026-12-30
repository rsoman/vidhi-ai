@spec-072
Feature: A small fix is checked on its changes only
  After a fix of non-blocking findings, the review and QA look at the fix and what it touches.
  The engineer can check its own files for missing explanations before it pushes.

  @AC1
  Scenario: The review after a small fix is scoped
    Given a PR built at c1, reviewed and signed off by QA at c1
    And finding "R2" is not blocking
    And a fix answered "R2"
    When the review is about to start
    Then its prompt says "Scoped check of the fix for R2, commits c1 to c2."
    And its prompt says "the code they affect"

  @AC2
  Scenario: QA after a small fix runs every test and carries over the rest
    Given a PR built at c1, reviewed and signed off by QA at c1
    And finding "D1" is not blocking
    And a fix answered "D1"
    When QA is about to start
    Then its prompt says "Scoped check of the fix for D1, commits c1 to c2."
    And its prompt says "Run every automated test"
    And its prompt says "Carried over from c1"

  @AC3
  Scenario Outline: A fix of a blocking finding gets the full check
    Given a PR built at c1, reviewed and signed off by QA at c1
    And finding "R2" is not blocking
    And finding "R4" is blocking
    And a fix answered "<answered>"
    When <step> is about to start
    Then its prompt says "Full check: R4 is blocking."
    And its prompt does not say "Scoped check"

    Examples:
      | answered | step           |
      | R4       | the review     |
      | R4       | QA             |
      | R2,R4    | the review     |
      | R2,R4    | QA             |

  @AC3
  Scenario: A finding the owner blocks after the fix counts
    Given a PR built at c1, reviewed and signed off by QA at c1
    And finding "R2" is not blocking
    And a fix answered "R2"
    And the owner blocks "R2"
    When the review is about to start
    Then its prompt says "Full check: R2 is blocking."

  @AC3
  Scenario: QA that has never signed off the PR checks everything
    Given a PR built at c1 and reviewed at c1, with no QA run yet
    And finding "R2" is not blocking
    And a fix answered "R2"
    When QA is about to start
    Then its prompt says "Full check: QA has not signed off this PR before."

  @AC3
  Scenario: A fix with no recorded finding gets the full check
    Given a PR built at c1, reviewed and signed off by QA at c1
    And a fix that names no finding
    When the review is about to start
    Then its prompt says "Full check: the fix answered no finding the harness recorded."

  @AC3
  Scenario: The first review and QA of a build have nothing added, as before
    Given a PR built at c1 with no review yet
    When the review is about to start
    Then its prompt has no check scope
    And its prompt is only "/vidhi:review 7"

  @AC4
  Scenario: A scoped check raises problems in the changed code and only bugs elsewhere
    Given a PR built at c1, reviewed and signed off by QA at c1
    And finding "R2" is not blocking
    And a fix answered "R2"
    When the review is about to start
    Then its prompt says "is a finding as usual"
    And its prompt says "only when it is a real bug or a security hole"

  @AC5
  Scenario: Two small fixes in a row are each read from where the last check ended
    Given a PR built at c1, reviewed and signed off by QA at c1
    And finding "R2" is not blocking
    And finding "R3" is not blocking
    And a fix answered "R2"
    And the review and QA ended well at c2
    And a fix answered "R3"
    When QA is about to start
    Then its prompt says "Scoped check of the fix for R3, commits c2 to c3."

  @AC5
  Scenario: A check that failed does not move where the last check ended
    Given a PR built at c1, reviewed and signed off by QA at c1
    And finding "R2" is not blocking
    And finding "R3" is not blocking
    And a fix answered "R2"
    And the review ended in an error at c2
    And a fix answered "R3"
    When the review is about to start
    Then its prompt says "Scoped check of the fix for R2, R3, commits c1 to c3."

  @AC3
  Scenario: A blocking fix that ended in an error is not hidden by a later small one
    Given a PR built at c1, reviewed and signed off by QA at c1
    And finding "R4" is blocking
    And finding "R2" is not blocking
    And a fix that did not finish answered "R4"
    And a fix answered "R2"
    When QA is about to start
    Then its prompt says "Full check: R4 is blocking."

  @AC5
  Scenario: Another review of an unchanged PR is a full check
    Given a PR built at c1, reviewed and signed off by QA at c1
    And finding "R2" is not blocking
    And a fix answered "R2"
    And the review and QA ended well at c2
    When the review is about to start
    Then its prompt says "Full check: the PR has not changed since the last check."

  @AC7
  Scenario: Code with no explanation and code in another language are named
    Given a committed Python file with a function that has no explanation
    And a committed TypeScript file
    When the engineer runs the early explanation check
    Then it ends with 1 and says "No explanation: `bare` in app.py, line 1. Add one line that says what it does."
    And it says "Not checked: web.ts (only Python is checked)."

  @AC8
  Scenario: The command, the comment after the push and the gate say the same
    Given a committed Python file with a function that has no explanation
    And a committed TypeScript file
    And a committed Python file that Python cannot read
    When the engineer runs the early explanation check
    And the harness checks the same commit after the push
    Then the comment says what the command said, and the gate names the same places

  @AC9
  Scenario: The early explanation check posts nothing and changes no file
    Given a committed Python file with a function that has no explanation
    When the engineer runs the early explanation check
    Then the PR has no new comment and no file differs from before

  @AC9
  Scenario: Nothing to name is said in one sentence
    Given a committed Python file whose functions all have an explanation
    When the engineer runs the early explanation check
    Then it ends with 0 and says "Every Python function, method and class in the changed files has an explanation."

  @AC9
  Scenario: A file Python cannot read is named
    Given a committed Python file that Python cannot read
    When the engineer runs the early explanation check
    Then it says "Not checked: broken.py (Python cannot read it)."

  @AC9
  Scenario: A base commit that is not here is not judged
    Given a committed Python file with a function that has no explanation
    And the PR's base commit is not in the clone
    When the engineer runs the early explanation check
    Then it ends with 2 and says "is not in this clone"

  @AC10
  Scenario: The check after the push still names the code, also when the command was never run
    Given a committed Python file with a function that has no explanation
    When the harness checks the same commit after the push
    Then the gate names `bare` in app.py

  @AC11
  Scenario: The harness runs the command outside the container, with the container's commits
    When the container asks for the early explanation check
    Then the harness accepts it and takes the container's commits

  @AC13
  Scenario: Work that is not committed is named and nothing is read
    Given a committed Python file with a function that has no explanation
    And one file is changed and another added without committing them
    When the engineer runs the early explanation check
    Then it ends with 1, says "Commit or remove these first, then check again:" and names both
    And it does not say "No explanation"
