Feature: No team member approves or merges
  Spec 002 AC24: only the owner can pass a gate or merge; no team member can merge.
  ADR 0001 section 6: the guard blocks merge and approve commands in every role.

  Background:
    Given the example project settings

  @AC24
  Scenario Outline: Merge and approve commands are blocked for every role
    Given the role "<role>"
    When it runs the command "<command>"
    Then the action is blocked
    And the reason mentions "owner"

    Examples:
      | role          | command                                                        |
      | engineer      | gh pr merge 3 --squash                                         |
      | lead-engineer | gh pr review 3 --approve                                       |
      | qa            | gh pr review 3 -a                                              |
      | engineer      | gh api -X PUT repos/acme/example/pulls/3/merge                 |
      | lead-engineer | gh api repos/acme/example/pulls/3/reviews -f event=APPROVE     |
      | engineer      | git push origin HEAD:main                                      |
      | engineer      | gh -R acme/example pr merge 3                                  |
      | engineer      | gh --repo acme/example pr merge 3                              |
      | engineer      | gh pr -R acme/example merge 3                                  |
      | engineer      | git -C . push origin main                                      |
      | engineer      | env gh pr merge 3                                              |
      | engineer      | command gh pr merge 3                                          |
      | engineer      | GH_TOKEN=x gh pr merge 3                                       |
      | engineer      | bash -c 'gh pr merge 3'                                        |
      | lead-engineer | gh pr review 3 --approve=true                                  |
      | lead-engineer | gh pr review 3 -ab ok                                          |
      | engineer      | gh api --method PUT repos/acme/example/pulls/3/merge           |
      | engineer      | gh api graphql -f query='mutation { mergePullRequest(input: {}) { clientMutationId } }' |
      | engineer      | gh api graphql -f query='mutation { enablePullRequestAutoMerge(input: {}) { clientMutationId } }' |
      | engineer      | gh auth token                                                  |

  @AC24
  Scenario Outline: Other pull request commands are still allowed
    Given the role "lead-engineer"
    When it runs the command "<command>"
    Then the action is allowed

    Examples:
      | command                                   |
      | gh pr view 3                              |
      | gh pr review 3 --comment -b "Looks fine"  |
      | gh pr diff 3                              |
      | gh pr review 3 -b "Needs a test"          |
      | git push origin feature-branch            |

  @AC24
  Scenario: The owner's own session may merge
    Given no role
    When it runs the command "gh pr merge 3 --squash"
    Then the action is allowed
