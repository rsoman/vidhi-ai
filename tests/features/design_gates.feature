Feature: Design starts from approved ACs, and tests wait for an approved design
  Spec 009 AC1 to AC4: the design step refuses until an approver has approved the ACs, and
  refuses a spec whose PR has no `screens` label applied by an approver. harness-step checks both
  before Claude runs, and reads the label as it is when the step starts.
  Spec 009 AC8 to AC10 and AC13: on a spec that changes screens, the tests step also waits until
  an approver approved the latest design; a spec without the label goes straight to tests.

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

  @spec009_AC8
  Scenario: Tests do not start before the design is approved
    Given "the-owner" put the "screens" label on the PR
    And "the-owner" commented "/approve-spec"
    And PR 7 already has a run record for step "design"
    When the owner runs "harness-step tests 7"
    Then the command fails
    And Claude did not run
    And the refusal mentions "/approve-design"

  @spec009_AC8
  Scenario: Tests do not start before there is a design to approve
    Given "the-owner" put the "screens" label on the PR
    And "the-owner" commented "/approve-spec"
    And "the-owner" commented "/approve-design"
    When the owner runs "harness-step tests 7"
    Then the command fails
    And Claude did not run
    And the refusal mentions "No design has been posted yet"

  @spec009_AC8
  Scenario: Tests start once the latest design is approved
    Given "the-owner" put the "screens" label on the PR
    And "the-owner" commented "/approve-spec"
    And PR 7 already has a run record for step "design"
    And "the-owner" commented "/approve-design"
    And the plan is approved
    When the owner runs "harness-step tests 7"
    Then Claude ran "/vidhi:tests 7" with role "engineer"

  @spec009_AC9
  Scenario: A design approval from the agent App is ignored, and the step says so
    Given "the-owner" put the "screens" label on the PR
    And "the-owner" commented "/approve-spec"
    And PR 7 already has a run record for step "design"
    And "acme-team[bot]" commented "/approve-design"
    When the owner runs "harness-step tests 7"
    Then the command fails
    And Claude did not run
    And the refusal mentions "ignored /approve-design from acme-team[bot]"

  @spec009_AC10
  Scenario: A design revised after the approval needs a new approval
    Given "the-owner" put the "screens" label on the PR
    And "the-owner" commented "/approve-spec"
    And PR 7 already has a run record for step "design"
    And "the-owner" commented "/approve-design"
    And PR 7 already has a run record for step "design"
    When the owner runs "harness-step tests 7"
    Then the command fails
    And Claude did not run
    And the refusal mentions "/approve-design"

  @spec009_AC13
  Scenario: A spec without the screens label goes from approved ACs to tests
    Given "the-owner" commented "/approve-spec"
    And the plan is approved
    When the owner runs "harness-step tests 7"
    Then Claude ran "/vidhi:tests 7" with role "engineer"

  @spec009_AC13
  Scenario: The tests step refuses when someone else took an approver's screens label off
    Given "the-owner" put the "screens" label on the PR
    And "the-owner" commented "/approve-spec"
    And "acme-team[bot]" took the "screens" label off the PR
    When the owner runs "harness-step tests 7"
    Then the command fails
    And Claude did not run
    And the refusal mentions "acme-team[bot] changed the screens label"

  @spec009_AC1
  Scenario: The design step refuses when someone else took an approver's screens label off
    Given "the-owner" put the "screens" label on the PR
    And "the-owner" commented "/approve-spec"
    And "acme-team[bot]" took the "screens" label off the PR
    When the owner runs "harness-step design 7"
    Then the command fails
    And Claude did not run
    And the refusal mentions "acme-team[bot] changed the screens label"

  @spec009_AC11
  Scenario: An approval posted before any design gets one reply, and is not repeated
    Given "the-owner" put the "screens" label on the PR
    And "the-owner" commented "/approve-spec"
    And "the-owner" commented "/approve-design"
    When the owner runs "harness-step tests 7"
    And the owner runs "harness-step tests 7"
    Then PR 7 has 1 reply saying "no design had been posted"

  @spec009_AC11
  Scenario: The design step also answers an approval posted before any design
    Given "the-owner" put the "screens" label on the PR
    And "the-owner" commented "/approve-spec"
    And "the-owner" commented "/approve-design"
    When the owner runs "harness-step design 7"
    Then PR 7 has 1 reply saying "no design had been posted"

  @spec009_AC11
  Scenario: An approval on a spec without screens gets a reply, and tests still start
    Given "the-owner" commented "/approve-spec"
    And "the-owner" commented "/approve-design"
    And the plan is approved
    When the owner runs "harness-step tests 7"
    Then Claude ran "/vidhi:tests 7" with role "engineer"
    And PR 7 has 1 reply saying "does not change screens"

  @spec009_AC11
  Scenario: An approval that came after a design gets no such reply
    Given "the-owner" put the "screens" label on the PR
    And "the-owner" commented "/approve-spec"
    And PR 7 already has a run record for step "design"
    And "the-owner" commented "/approve-design"
    When the owner runs "harness-step tests 7"
    Then PR 7 has 0 replies saying "counts for nothing"

  @spec009_AC11
  Scenario: The agent App's approval gets no reply
    Given "the-owner" commented "/approve-spec"
    And "acme-team[bot]" commented "/approve-design"
    When the owner runs "harness-step tests 7"
    Then PR 7 has 0 replies saying "counts for nothing"

  @spec009_AC12
  Scenario: The first run past the design gate pins the approved screens
    Given "the-owner" put the "screens" label on the PR
    And "the-owner" commented "/approve-spec"
    And the designer posted the screens
    And PR 7 already has a run record for step "design"
    And "the-owner" commented "/approve-design"
    And the plan is approved
    When the owner runs "harness-step tests 7"
    And the owner runs "harness-step tests 7"
    Then PR 7 has 1 design pin
    And the newest pin links the screens comment and the approval

  @spec009_AC12
  Scenario: A newly approved version gets its own pin
    Given "the-owner" put the "screens" label on the PR
    And "the-owner" commented "/approve-spec"
    And the designer posted the screens
    And PR 7 already has a run record for step "design"
    And "the-owner" commented "/approve-design"
    And the plan is approved
    When the owner runs "harness-step tests 7"
    And the designer posted the screens
    And PR 7 already has a run record for step "design"
    And "the-owner" commented "/approve-design"
    And the owner runs "harness-step tests 7"
    Then PR 7 has 2 design pins
    And the newest pin links the screens comment and the approval

  @spec009_AC12
  Scenario: With no marked screens comment the pin links the design run record
    Given "the-owner" put the "screens" label on the PR
    And "the-owner" commented "/approve-spec"
    And PR 7 already has a run record for step "design"
    And "the-owner" commented "/approve-design"
    And the plan is approved
    When the owner runs "harness-step tests 7"
    Then PR 7 has 1 design pin
    And the newest pin links the design run record

  @spec009_AC13
  Scenario: A spec without screens gets no pin
    Given "the-owner" commented "/approve-spec"
    When the owner runs "harness-step tests 7"
    Then PR 7 has 0 design pins
