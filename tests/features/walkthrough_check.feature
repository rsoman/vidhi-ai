Feature: An AI-built PR cannot be marked ready without a walkthrough of its current code
  Spec 002 AC23: the owner gets a walkthrough of the final code before merging, and a push after
  the walkthrough needs a fresh one. Ported from Vaikhari's walkthrough_check.feature (spec 014
  AC23, plan check C22). Only a walkthrough posted by a trusted account (an approver, the
  project's agent App or GitHub Actions) counts.

  @AC23
  Scenario Outline: The walkthrough check on a PR
    Given PR 7 with head "abc1234" labelled "<label>"
    And <walkthrough>
    When the walkthrough check runs on PR 7
    Then the check <result>

    Examples:
      | label    | walkthrough                                                      | result |
      | owner:ai | no walkthrough comment                                           | fails  |
      | owner:ai | a walkthrough comment by "acme-team[bot]" for head "old0000"     | fails  |
      | owner:ai | a walkthrough comment by "acme-team[bot]" for head "abc1234"     | passes |
      | owner:ai | a walkthrough comment by "the-owner" for head "abc1234"          | passes |
      | owner:ai | a walkthrough comment by "someone-else" for head "abc1234"       | fails  |
      | owner:ai | a walkthrough comment of project "other" for head "abc1234"      | fails  |
      | none     | no walkthrough comment                                           | passes |

  @AC23
  Scenario: The result is posted as a commit status on the head, so a later comment can turn it green
    Given PR 7 with head "abc1234" labelled "owner:ai"
    And no walkthrough comment
    When the walkthrough check runs on PR 7
    Then commit "abc1234" has status "harness/walkthrough" set to "failure"
    When a walkthrough comment by "acme-team[bot]" for head "abc1234" is added
    And the walkthrough check runs on PR 7
    Then commit "abc1234" has status "harness/walkthrough" set to "success"

  @AC23
  Scenario: A failing check says which command makes a fresh walkthrough
    Given PR 7 with head "abc1234" labelled "owner:ai"
    And a walkthrough comment by "acme-team[bot]" for head "old0000"
    When the walkthrough check runs on PR 7
    Then the status description mentions "/vidhi:walkthrough 7"
