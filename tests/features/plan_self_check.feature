@spec-071
Feature: The engineer checks a revised plan before pushing it
  A plan changed to handle a finding comes with a self-check that covers each such finding.

  Background:
    Given a PR with a plan the lead engineer challenged, with the findings P1 and P2

  @AC11
  Scenario: A revised plan with a self-check for each finding is finished
    When the plan step handles P1 and P2 and checks P1 and P2
    Then the plan step finishes

  @AC12
  Scenario: A revised plan with no self-check is not finished
    When the plan step handles P1 and P2 and checks nothing
    Then the plan step does not finish and the PR says "The step changed the plan with no self-check. It has to cover P1, P2. Run the step again."

  @AC12
  Scenario: A self-check that leaves out a finding is not finished
    When the plan step handles P1 and P2 and checks P1
    Then the plan step does not finish and the PR says "The self-check does not cover P2. Run the step again."

  @AC12
  Scenario: A self-check that does not say what else uses the change is not finished
    When the plan step handles P1 and P2 and lists no other use
    Then the plan step does not finish and the PR says "The self-check does not say what else uses the change. Run the step again."

  @AC12
  Scenario: The next run has to check what an unfinished run changed
    Given a plan run that handled P1 and P2 with no self-check
    When the next plan run changes nothing and checks nothing
    Then the plan step does not finish and the PR says "It has to cover P1, P2."

  @AC12
  Scenario: The next run can finish with the self-check alone
    Given a plan run that handled P1 and P2 with no self-check
    When the next plan run changes nothing and checks P1 and P2
    Then the plan step finishes

  @AC11
  Scenario: A finding that was rejected needs no self-check
    When the plan step rejects P1 and P2 and changes the plan
    Then the plan step finishes

  @AC11
  Scenario: A later change with nothing new to handle needs no self-check
    Given a finished plan run that handled and checked P1 and P2
    When the next plan run changes the plan and checks nothing
    Then the plan step finishes

  @AC12
  Scenario: A finding the lead engineer read again and left open needs a new self-check
    Given a finished plan run that handled and checked P1 and P2
    And the lead engineer challenged the plan again
    When the next plan run changes the plan and checks nothing
    Then the plan step does not finish and the PR says "It has to cover P1, P2."

  @AC12
  Scenario: A rejected finding that the approver upheld needs a self-check
    Given a finished plan run that rejected P1 and P2
    And the approver upheld P1
    When the next plan run changes the plan and checks nothing
    Then the plan step does not finish and the PR says "It has to cover P1."

  @AC11
  Scenario: Only the findings the plan was changed for need a heading
    When the plan step accepts P1, rejects P2 and checks P1
    Then the plan step finishes

  @AC11
  Scenario: A finding offered as a risk needs no self-check
    When the plan step offers P1 and P2 as risks and lists them
    Then the plan step finishes

  @AC12
  Scenario: A self-check written by someone outside the team does not count
    Given someone outside the team posted a self-check for P1 and P2
    When the plan step handles P1 and P2 and checks nothing
    Then the plan step does not finish and the PR says "It has to cover P1, P2."

  @AC11
  Scenario: The self-check of a run that did not finish still counts
    Given a plan run that checked P1 and P2 and also changed the code
    When the next plan run changes nothing and checks nothing
    Then the plan step finishes
