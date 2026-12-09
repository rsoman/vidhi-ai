Feature: The project names its approvers
  Spec 001 AC13: a gate passes only on a comment from a person the project names as an approver,
  never on anything a team run posts. AC14: with no approver named, no gate passes and the harness
  says what to set. AC15: more than one approver works without a harness change. The approvers are
  the logins in the variable the project's settings name (HARNESS_OWNER in the example project),
  separated by commas.

  Background:
    Given the example project settings

  @spec001_AC15
  Scenario: One approver
    Given the owner variable holds "the-owner"
    Then the approvers are "the-owner"

  @spec001_AC15
  Scenario: Several approvers, with spaces and empty entries ignored
    Given the owner variable holds " the-owner , second-owner,, "
    Then the approvers are "the-owner, second-owner"

  @spec001_AC14
  Scenario: No variable set means no approver
    Given the owner variable is not set
    Then there are no approvers

  @spec001_AC14
  Scenario: A variable with only commas and spaces means no approver
    Given the owner variable holds " , ,"
    Then there are no approvers

  @spec001_AC13
  Scenario: A bot login can never be an approver
    Given the owner variable holds "the-owner, acme-team[bot]"
    Then reading the approvers fails, naming "HARNESS_OWNER" and "acme-team[bot]"

  @spec001_AC13
  Scenario: Every approver is a trusted account
    Given the owner variable holds "the-owner, second-owner"
    And no agent App slug is set
    Then the trusted accounts are "github-actions[bot], the-owner, second-owner"
