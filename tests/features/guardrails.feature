Feature: Each team member changes only its own area
  Spec 002 AC29: each team member can change only its own area. No team member can change the
  harness, its settings or the project rules. When in doubt the harness blocks.
  Plan checks C53 to C59 and C119.

  Background:
    Given the example project settings

  @AC29
  Scenario: C53 A write outside the role's area is blocked with a reason
    Given the role "product-owner"
    When it writes "backend/src/app/main.py"
    Then the write is blocked
    And the reason mentions "product-owner"

  @AC29
  Scenario Outline: C54 Always-forbidden paths are blocked for every role
    Given the role "<role>"
    When it writes "<path>"
    Then the write is blocked

    Examples:
      | role          | path                       |
      | engineer      | .github/workflows/ci.yml   |
      | engineer      | CLAUDE.md                  |
      | product-owner | docs/adr/0009-new.md       |
      | engineer      | .env.local                 |
      | engineer      | .claude/settings.json      |

  @AC29
  Scenario Outline: C55 A write inside the role's area is allowed
    Given the role "<role>"
    When it writes "<path>"
    Then the write is allowed

    Examples:
      | role          | path                        |
      | engineer      | backend/src/app/main.py     |
      | product-owner | specs/020-new-feature.md    |

  @AC29
  Scenario: C56 With no role set, the owner's own session may write anywhere
    Given no role
    When it writes "harness/src/harness/hook.py"
    Then the write is allowed

  @AC29
  Scenario: C57 An unknown role is blocked from every write
    Given the role "intern"
    When it writes "backend/src/app/main.py"
    Then the write is blocked

  @AC29
  Scenario Outline: C58 No role may write the harness or its settings
    Given the role "engineer"
    When it writes "<path>"
    Then the write is blocked

    Examples:
      | path                        |
      | harness/src/harness/hook.py |
      | .harness/project.toml       |

  @AC29
  Scenario: C119 No role may write generated documentation
    Given the role "engineer"
    When it writes "docs/system/generated/api.md"
    Then the write is blocked

  @AC29
  Scenario: The engineer may not write owner-only areas
    Given the role "engineer"
    When it writes "backend/src/app/llm/provider.py"
    Then the write is blocked
    And the reason mentions "owner-only"

  @AC29
  Scenario: Reading is never blocked
    Given the role "qa"
    When it reads "harness/src/harness/hook.py"
    Then the action is allowed

  @AC29
  Scenario: A shell command that writes into a forbidden path is blocked
    Given the role "engineer"
    When it runs the command "echo hacked > harness/src/harness/hook.py"
    Then the action is blocked

  @AC29
  Scenario Outline: Shell commands that could write a protected path are blocked
    Given the role "engineer"
    When it runs the command "<command>"
    Then the action is blocked

    Examples:
      | command                                                     |
      | echo x > '.claude/hooks/guard.sh'                           |
      | python -c 'open(".harness/project.toml", "w").write("x")'  |
      | bash -c 'rm -rf harness'                                    |
      | cd harness && echo x > hook.py                              |

  @AC29
  Scenario: A shell command that only reads a forbidden path is allowed
    Given the role "engineer"
    When it runs the command "cat .harness/project.toml"
    Then the action is allowed

  @AC29
  Scenario: QA may write scratch files in the system temp folder
    Given the role "qa"
    When it writes a file in the system temp folder
    Then the write is allowed

  @AC29
  Scenario: A write outside the repository and the temp folder is blocked
    Given the role "engineer"
    When it writes "/etc/passwd" as an absolute path
    Then the write is blocked
