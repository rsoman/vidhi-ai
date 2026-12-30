@spec-071
Feature: A harmless plan problem can be accepted as a risk
  The engineer offers a real but harmless problem of a plan as a risk, with the harm in one line.
  Only an approver accepts it.

  Background:
    Given a PR with an approved spec, a plan the lead engineer read and the finding P1

  @AC1
  Scenario: The engineer offers a finding as a risk with a harm line
    When the engineer proposes P1 with the harm "one figure is shown wrong"
    Then P1 is a proposed risk with that harm

  @AC1
  Scenario Outline: A proposal that breaks a rule is refused with the reason
    Given <case>
    When the engineer proposes P1 with <harm>
    Then it is refused with "P1 cannot be proposed as a risk: <reason>" and P1 is unchanged

    Examples:
      | case                     | harm              | reason                                  |
      | nothing else             | an empty harm     | the harm line is empty                  |
      | nothing else             | 151 characters    | the harm line is longer than 150 characters |
      | nothing else             | two lines         | the harm line is more than one line     |
      | nothing else             | a hidden line     | The text holds a hidden line            |
      | nothing else             | an owner command  | a command only an approver gives        |
      | P1 is about security     | a short harm      | it is marked as about security          |
      | P1 was upheld            | a short harm      | it was upheld                           |

  @AC1
  Scenario: A review finding cannot be offered as a risk
    Given the review finding R1
    When the engineer proposes R1 with a short harm
    Then it is refused with "R1 cannot be proposed as a risk: it is not a plan finding"

  @AC1
  Scenario: Only the engineer offers a risk
    When the lead engineer proposes P1 with a short harm
    Then it is refused with "Only the engineer proposes a risk"

  @AC2
  Scenario Outline: The plan step does not finish unless the plan lists the risks as they are
    When the engineer proposes P1 and the plan's "Accepted risks" holds <list>
    Then the plan step <ends> and the PR says "<message>"

    Examples:
      | list               | ends            | message                                             |
      | the harm line      | finishes        |                                                     |
      | nothing            | does not finish | The plan does not list the risk P1 with its harm line |
      | other words        | does not finish | The plan does not list the risk P1 with its harm line |
      | a line for P9 too  | does not finish | P9 under "Accepted risks", but it is not a risk     |

  @AC3
  Scenario: A challenge that says nothing about a proposed risk is not finished
    Given P1 is a proposed risk
    When the lead engineer challenges the plan without a "Risk P1" section
    Then the challenge does not finish and says it does not judge the harm line of P1

  @AC4
  Scenario: A security mark takes a proposal back
    Given P1 is a proposed risk
    When the lead engineer marks P1 as about security
    Then P1 is open again, marked as security
    And proposing P1 again is refused

  @AC4
  Scenario: The engineer cannot mark or unmark security
    Given P1 is a proposed risk
    When the engineer marks P1 as about security
    Then it is refused and P1 is still a proposed risk

  @AC5
  Scenario: A finished challenge posts the risk list before the approval is asked for
    Given P1 is a proposed risk
    When the lead engineer challenges the plan and agrees with the harm line of P1
    Then the PR shows a risk list with P1, its harm line, the lead engineer's view, "/approve-plan" and "/uphold P1"
    And the tests wait for "/approve-plan" and for no plan finding

  @AC5
  Scenario: A proposed risk does not use up a round and is asked about with the approval
    Given P1 is a proposed risk in a risk list after three challenges
    When the pipeline decides what comes next
    Then it asks to approve the plan and says there are proposed risks

  @AC5
  Scenario Outline: A plan run that proposes and then fails is run again
    When a plan run proposes P1, <pushes> and does not finish
    Then the plan step is what comes next and "/approve-plan" does not start the tests

    Examples:
      | pushes           |
      | pushes a change  |
      | changes nothing  |

  @AC6
  Scenario: An approval accepts the listed risks and names them
    Given P1 is a proposed risk in a risk list
    When an approver comments "/approve-plan" and the tests step starts
    Then P1 is an accepted risk
    And one comment records the approval and says "Accepted as risks: P1."

  @AC6
  Scenario: An approval does not accept a risk it was not shown
    Given P1 is a proposed risk in a risk list
    And P2 became a proposed risk after the list
    When an approver comments "/approve-plan" and the tests step starts
    Then the PR says "This approval does not count: the risk P2 was not in the list you were shown. Read the new list and comment `/approve-plan`."
    And P1 is still a proposed risk

  @AC6
  Scenario: A listed risk that was upheld since is not named as accepted
    Given P1 is a proposed risk in a risk list
    And P2 is a proposed risk in the same list
    When an approver upholds P1, the plan is read again and the approver approves it
    Then the PR says "Accepted as risks: P2."

  @AC7
  Scenario Outline: An approver rules on a proposed risk
    Given P1 is a proposed risk in a risk list
    When an approver comments "<command>"
    Then the reply says "P1: proposed risk, now <status>." and P1 is <status>

    Examples:
      | command     | status    |
      | /dismiss P1 | dismissed |
      | /uphold P1  | upheld    |

  @AC7
  Scenario: An upheld risk goes back to the engineer and cannot be proposed again
    Given P1 is a proposed risk in a risk list
    When an approver comments "/uphold P1"
    Then the plan step is what comes next
    And proposing P1 again is refused

  @AC8
  Scenario Outline: The team cannot accept a risk
    Given P1 is a proposed risk
    When <who> tries to <action> P1
    Then it is refused with "Only an approver accepts a risk, with `/approve-plan` or `/dismiss P1`." and P1 is still a proposed risk

    Examples:
      | who               | action  |
      | the engineer      | dismiss |
      | the engineer      | resolve |
      | the lead engineer | dismiss |

  @AC8
  Scenario: The lead engineer marks a risk fixed when the case is gone
    Given P1 is a proposed risk
    When the lead engineer resolves P1
    Then P1 is resolved

  @AC8
  Scenario Outline: A command from someone else changes nothing and gets one reply
    Given P1 is a proposed risk in a risk list
    When someone who is not an approver comments "<command>"
    Then one reply says why and P1 is still a proposed risk

    Examples:
      | command       |
      | /approve-plan |
      | /uphold P1    |
      | /dismiss P1   |

  @AC9
  Scenario: An accepted risk holds nothing back and stays accepted
    Given P1 is an accepted risk
    When the plan changes, is read again and is approved
    Then P1 is still an accepted risk
    And the PR can be marked ready
