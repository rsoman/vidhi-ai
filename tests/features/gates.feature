Feature: Steps wait for the approvers' gates
  Spec 002 AC8, AC12 and AC24: tests start only after an approver approves the ACs, code starts
  only after the test review has no open blocking finding, and only an approver's commands count.
  Spec 001 AC13 to AC15: the approvers are the logins the project names; with none named, no gate
  passes and the harness says what to set; any of several approvers can pass a gate. harness-step
  checks the gates before Claude runs, so no agent can skip them.

  Background:
    Given the example project on PR 7 with head "abc1234"
    And Claude finishes the run with 12 turns in 90 seconds using two models

  @AC8
  Scenario: Tests do not start before an approver approves the ACs
    When the owner runs "harness-step tests 7"
    Then the command fails
    And Claude did not run
    And the refusal mentions "/approve-spec"

  @AC8
  Scenario: Tests start once an approver approved the ACs
    Given "the-owner" commented "/approve-spec"
    And the plan is approved
    When the owner runs "harness-step tests 7"
    Then Claude ran "/vidhi:tests 7" with role "engineer"

  @AC24
  Scenario: An approval from anyone but an approver is ignored, and the step says so
    Given "someone-else" commented "/approve-spec"
    When the owner runs "harness-step tests 7"
    Then the command fails
    And Claude did not run
    And the refusal mentions "ignored /approve-spec from someone-else"

  @spec001_AC13
  Scenario: An approval posted by the agent App is ignored
    Given "acme-team[bot]" commented "/approve-spec"
    When the owner runs "harness-step tests 7"
    Then the command fails
    And Claude did not run

  @AC24
  Scenario: The command must be the whole first line of the comment
    Given "the-owner" commented "I will /approve-spec tomorrow"
    When the owner runs "harness-step tests 7"
    Then the command fails
    And Claude did not run

  @spec001_AC15
  Scenario: Any of several approvers can approve the ACs
    Given the approvers are "the-owner, second-owner"
    And "second-owner" commented "/approve-spec"
    And the plan is approved
    When the owner runs "harness-step tests 7"
    Then Claude ran "/vidhi:tests 7" with role "engineer"

  @spec001_AC14
  Scenario: With no approver named, no gate passes and the refusal says what to set
    Given no approver is named
    And "the-owner" commented "/approve-spec"
    When the owner runs "harness-step tests 7"
    Then the command fails
    And Claude did not run
    And the refusal mentions "Set HARNESS_OWNER"

  @AC12
  Scenario: Code does not start while a blocking test finding is open
    Given the ledger has an open blocking test finding "T1"
    When the owner runs "harness-step implement 7"
    Then the command fails
    And Claude did not run
    And the refusal mentions "T1"

  @AC12
  Scenario: Code starts when no blocking test finding is open
    Given the ledger has no open blocking test finding
    When the owner runs "harness-step implement 7"
    Then Claude ran "/vidhi:implement 7" with role "engineer"
