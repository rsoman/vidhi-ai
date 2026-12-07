Feature: The test guard finds the freeze point on the PR
  Spec 002 AC12 and AC24. Plan checks C60 and C62.

  Background:
    Given an AI-built PR 7 in a repository with a frozen test "backend/tests/test_words.py"

  @AC12
  Scenario: C62 The freeze point comes from the test review's run record
    Given the bot posted a test review run record with the freeze point
    And the engineer replaced a line in "backend/tests/test_words.py"
    When the test guard checks PR 7
    Then the test guard fails

  @AC12
  Scenario: C62 A run record from an untrusted account is ignored
    Given "mallory" posted a test review run record with the freeze point
    And the engineer changed "backend/src/app/words.py" in an "Implement AC1" commit
    When the test guard checks PR 7
    Then the test guard fails
    And the guard message mentions "no freeze point"

  @AC24
  Scenario: C60 The owner's /allow-test-change lets a frozen test change
    Given the bot posted a test review run record with the freeze point
    And the engineer replaced a line in "backend/tests/test_words.py"
    And "the-owner" commented "/allow-test-change"
    When the test guard checks PR 7
    Then the test guard passes

  @AC24
  Scenario: /allow-test-change from anyone else is ignored
    Given the bot posted a test review run record with the freeze point
    And the engineer replaced a line in "backend/tests/test_words.py"
    And "mallory" commented "/allow-test-change"
    When the test guard checks PR 7
    Then the test guard fails

  @AC12
  Scenario: A hand-built PR is not guarded
    Given PR 7 is labelled "owner:human" instead
    And the engineer replaced a line in "backend/tests/test_words.py"
    When the test guard checks PR 7
    Then the test guard passes

  @AC29
  Scenario: An AI-built PR that changes a protected path fails the guard
    Given the bot posted a test review run record with the freeze point
    And the engineer changed ".claude/settings.json" in an "Implement AC1" commit
    When the test guard checks PR 7
    Then the test guard fails
    And the guard message mentions ".claude/"

  @AC29
  Scenario: The owner's /allow-protected-change lets an AI-built PR change a protected path
    Given the bot posted a test review run record with the freeze point
    And the engineer changed ".claude/settings.json" in an "Implement AC1" commit
    And "the-owner" commented "/allow-protected-change"
    When the test guard checks PR 7
    Then the test guard passes

  @AC12
  Scenario: C62 Any commit other than scenarios or red tests counts as implementation
    Given the engineer changed "backend/src/app/words.py" in an "Update words lookup" commit
    When the test guard checks PR 7
    Then the test guard fails
    And the guard message mentions "no freeze point"

  @AC12
  Scenario: C62 Scenario and red commits alone need no freeze point yet
    Given the engineer changed "backend/tests/test_lookup.py" in an "Red: lookup" commit
    When the test guard checks PR 7
    Then the test guard passes
