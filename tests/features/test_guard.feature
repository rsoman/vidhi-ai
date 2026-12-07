Feature: Reviewed tests stay frozen
  Spec 002 AC12: once reviewed, tests cannot be changed or deleted without the owner's
  permission; new tests may be added. Plan checks C60 to C62.

  Background:
    Given a repository with a frozen test file "backend/tests/test_words.py"

  @AC12
  Scenario: C60 Changing a frozen test fails the guard
    When the engineer replaces a line in "backend/tests/test_words.py"
    Then the test guard fails
    And the guard message mentions "backend/tests/test_words.py"

  @AC12
  Scenario: C60 Deleting a frozen test fails the guard
    When the engineer deletes "backend/tests/test_words.py"
    Then the test guard fails

  @AC12
  Scenario: C60 The owner's permission lets a frozen test change
    When the engineer replaces a line in "backend/tests/test_words.py"
    And the owner allowed test changes
    Then the test guard passes

  @AC12
  Scenario: C60 Code changes alone pass the guard
    When the engineer changes "backend/src/app/words.py"
    Then the test guard passes

  @AC12
  Scenario: C61 A new test file passes the guard
    When the engineer adds "backend/tests/test_lookup.py"
    Then the test guard passes

  @AC12
  Scenario: C61 New tests appended to a frozen file pass the guard
    When the engineer appends a test to "backend/tests/test_words.py"
    Then the test guard passes

  @AC12
  Scenario: C60 A skip marker inserted into a frozen test fails the guard
    When the engineer inserts a skip marker above the test in "backend/tests/test_words.py"
    Then the test guard fails

  @AC12
  Scenario: C60 An early return inserted into a frozen test fails the guard
    When the engineer inserts an early return into the test in "backend/tests/test_words.py"
    Then the test guard fails

  @AC12
  Scenario: C62 Implementation without a recorded freeze point fails the guard
    Given no freeze point was recorded
    When the engineer changes "backend/src/app/words.py"
    Then the test guard fails
    And the guard message mentions "no freeze point"
