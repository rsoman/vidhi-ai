Feature: The harness always protects its own settings and the project's workflows
  Spec 001 AC12: the harness protects its own settings, the project's harness settings and the
  project's workflows from the team, whatever the project's settings say. A project can add
  protected areas but cannot remove these. ADR 0001 section 3 (the floor).

  Background:
    Given project settings whose forbidden list is only "docs/adr/"

  @spec001_AC12
  Scenario Outline: The floor is protected even when the project leaves it out
    Given the role "engineer"
    When it writes "<path>"
    Then the write is blocked
    And the reason mentions "No role may write <entry>"

    Examples:
      | path                       | entry      |
      | .harness/project.toml      | .harness/  |
      | .claude/settings.json      | .claude/   |
      | .github/workflows/ci.yml   | .github/   |
      | CLAUDE.md                  | CLAUDE.md  |
      | .env.local                 | .env*      |

  @spec001_AC12
  Scenario: The project's own protected areas still apply on top of the floor
    Given the role "engineer"
    When it writes "docs/adr/0009-new.md"
    Then the write is blocked
    And the reason mentions "No role may write docs/adr/"

  @spec001_AC12
  Scenario: A shell command into the floor is blocked even when the project leaves it out
    Given the role "engineer"
    When it runs the command "rm -rf .claude"
    Then the action is blocked

  @spec001_AC12
  Scenario: Writes outside the floor and the project's list follow the role's areas as before
    Given the role "engineer"
    When it writes "backend/app.py"
    Then the write is allowed
