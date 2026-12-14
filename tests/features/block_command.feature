Feature: The owner makes a finding blocking with one command
  Spec 002 AC42 (REV-10): an approver's "block R3" comment makes a finding blocking, shown as
  raised by the owner, and it goes through the loop like any blocking finding. The same command
  from anyone else changes nothing and gets a reply saying only the owner can use it. A resolved
  or dismissed finding cannot be revived this way; an unknown id gets a reply listing the open ids.
  Each command is answered once. harness-step applies waiting commands before its gates, and
  `harness-ledger commands <pr>` applies them on demand.

  Background:
    Given the example project on PR 7 with head "abc1234"
    And the ledger has non-blocking "R1", resolved "R2", dismissed "R3" and non-blocking "T1"

  @AC42
  Scenario: An approver's command makes the finding blocking, raised by the owner
    Given "the-owner" commented "block R1"
    When the owner commands are applied on PR 7
    Then the saved ledger shows "R1" as blocking, made blocking by "the-owner"
    And PR 7 has a reply to the command mentioning "R1 is now blocking"

  @AC42
  Scenario: The same command from anyone else changes nothing and gets a reply
    Given "someone-else" commented "block R1"
    When the owner commands are applied on PR 7
    Then the saved ledger shows "R1" as non-blocking
    And PR 7 has a reply to the command mentioning "only the owner"

  @AC42
  Scenario: The agent App cannot make a finding blocking
    Given "acme-team[bot]" commented "block R1"
    When the owner commands are applied on PR 7
    Then the saved ledger shows "R1" as non-blocking
    And PR 7 has a reply to the command mentioning "only the owner"

  @AC42
  Scenario Outline: A resolved or dismissed finding cannot be made blocking
    Given "the-owner" commented "block <id>"
    When the owner commands are applied on PR 7
    Then the saved ledger shows "<id>" as "<status>"
    And PR 7 has a reply to the command mentioning "raise a new finding"

    Examples:
      | id | status    |
      | R2 | resolved  |
      | R3 | dismissed |

  @AC42
  Scenario: An unknown id gets a reply listing the open ids
    Given "the-owner" commented "block R9"
    When the owner commands are applied on PR 7
    Then PR 7 has a reply to the command mentioning "Open ids: R1, T1"

  @AC42
  Scenario: Each command is answered once
    Given "the-owner" commented "block R1"
    When the owner commands are applied on PR 7
    And the owner commands are applied on PR 7
    Then PR 7 has 1 reply to the command

  @AC42
  Scenario: A reply to the command posted by someone else does not count as an answer
    Given "the-owner" commented "block R1"
    And "someone-else" answered that command
    When the owner commands are applied on PR 7
    Then the saved ledger shows "R1" as blocking, made blocking by "the-owner"

  @AC42 @AC12
  Scenario: harness-step applies the command before its gate, so the finding blocks code
    Given "the-owner" commented "block T1"
    When the owner runs "harness-step implement 7"
    Then the command fails
    And the refusal mentions "T1"
