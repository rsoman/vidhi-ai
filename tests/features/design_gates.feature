Feature: The design step starts only from approved ACs, on a spec that changes screens
  Spec 009 AC1 to AC4: the design step refuses until an approver has approved the ACs, and
  refuses a spec whose PR has no `screens` label applied by an approver. harness-step checks both
  before Claude runs, and reads the label as it is when the step starts.

  Background:
    Given the example project on PR 7 with head "abc1234"
    And Claude finishes the run with 12 turns in 90 seconds using two models

  @spec009_AC3
  Scenario: Design does not start before an approver approves the ACs
    Given "the-owner" put the "screens" label on the PR
    When the owner runs "harness-step design 7"
    Then the command fails
    And Claude did not run
    And the refusal mentions "/approve-spec"

  @spec009_AC3
  Scenario: An approval from anyone but an approver is ignored, and the step says so
    Given "the-owner" put the "screens" label on the PR
    And "acme-team[bot]" commented "/approve-spec"
    When the owner runs "harness-step design 7"
    Then the command fails
    And Claude did not run
    And the refusal mentions "ignored /approve-spec from acme-team[bot]"

  @spec009_AC3
  Scenario: With no approver named, design says what to set
    Given no approver is named
    And "the-owner" put the "screens" label on the PR
    And "the-owner" commented "/approve-spec"
    When the owner runs "harness-step design 7"
    Then the command fails
    And Claude did not run
    And the refusal mentions "Set HARNESS_OWNER"

  @spec009_AC3
  Scenario: Design starts once an approver approved the ACs on a spec that changes screens
    Given "the-owner" put the "screens" label on the PR
    And "the-owner" commented "/approve-spec"
    When the owner runs "harness-step design 7"
    Then Claude ran "/vidhi:design 7" with role "designer"

  @spec009_AC4
  Scenario: A spec without the screens label gets no design
    Given "the-owner" commented "/approve-spec"
    When the owner runs "harness-step design 7"
    Then the command fails
    And Claude did not run
    And the refusal mentions "does not change screens"

  @spec009_AC1
  Scenario: A screens label the agent App applied does not count, and the refusal names it
    Given "acme-team[bot]" put the "screens" label on the PR
    And "the-owner" commented "/approve-spec"
    When the owner runs "harness-step design 7"
    Then the command fails
    And Claude did not run
    And the refusal mentions "ignored the screens label applied by acme-team[bot]"

  @spec009_AC2
  Scenario: A label taken off after the ACs were approved is read the next time the step starts
    Given "the-owner" put the "screens" label on the PR
    And "the-owner" commented "/approve-spec"
    And "the-owner" took the "screens" label off the PR
    When the owner runs "harness-step design 7"
    Then the command fails
    And Claude did not run
    And the refusal mentions "does not change screens"
