Feature: Agents change the ledger only through the harness command
  Spec 002 AC19, AC20, AC21 and AC22. Plan checks C63, C64, C65, C69 to C71.

  Background:
    Given the example project on PR 7 with head "abc1234"

  @AC19
  Scenario: C65 Findings are admitted before they are saved
    When the reviewer adds a blocking finding "R1" citing no rule
    Then the saved ledger shows "R1" as non-blocking

  @AC22
  Scenario: C64 Adding findings twice keeps one ledger comment
    When the reviewer adds a blocking finding "R1" citing "AC3"
    And the reviewer adds a blocking finding "R2" citing "AC4"
    Then PR 7 has 1 ledger comment with 2 findings

  @AC22
  Scenario: C63 A refused move changes nothing and fails the command
    Given the reviewer added a blocking finding "R1" citing "AC3"
    When the engineer moves "R1" to "resolved"
    Then the command fails
    And the saved ledger shows "R1" as "open"

  @AC21
  Scenario: C71 A finding that repeats a resolved one stops the loop
    Given the ledger has "R1" citing "AC3" on "app.py" line 10, resolved
    When the reviewer adds a blocking finding "R2" citing "AC3" on "app.py" line 10
    Then PR 7 is labelled "ai:stuck"
    And PR 7 has a comment mentioning "repeats R1"

  @AC24
  Scenario: C43 An agent cannot decide a dispute, only the owner can
    Given the reviewer added a blocking finding "R1" citing "AC3"
    And the engineer moved "R1" to "disputed"
    When an agent with role "engineer" moves "R1" to "dismissed"
    Then the command fails
    And the saved ledger shows "R1" as "disputed"

  @AC24
  Scenario: An agent that dropped its role still cannot decide a dispute
    Given the reviewer added a blocking finding "R1" citing "AC3"
    And the engineer moved "R1" to "disputed"
    When an agent without a role, signed in as the agent App, moves "R1" to "dismissed"
    Then the command fails
    And the saved ledger shows "R1" as "disputed"

  @AC24
  Scenario: C43 The owner decides a dispute outside any agent role
    Given the reviewer added a blocking finding "R1" citing "AC3"
    And the engineer moved "R1" to "disputed"
    When the owner moves "R1" to "upheld"
    Then the saved ledger shows "R1" as "upheld"
