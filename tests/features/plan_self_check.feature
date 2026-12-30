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
