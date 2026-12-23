Feature: The walkthrough check of earlier versions always passes
  Spec 054 AC8: a project that still requires this check is never held up by it. The walkthrough is
  asked for by comment and is not a gate.

  @spec054_AC8
  Scenario Outline: The walkthrough check on a PR
    Given PR 7 with head "abc1234" labelled "<label>"
    And <walkthrough>
    When the walkthrough check runs on PR 7
    Then the check passes
    And commit "abc1234" has status "harness/walkthrough" set to "success"
    And the status description mentions "not needed"

    Examples:
      | label    | walkthrough                                                  |
      | owner:ai | no walkthrough comment                                       |
      | owner:ai | a walkthrough comment by "acme-team[bot]" for head "old0000" |
      | none     | no walkthrough comment                                       |
