Feature: The guard hook fails closed
  Spec 002 AC29 ("when in doubt the harness blocks") and AC35 (clear stop without settings).
  Plan checks C59 and C110.

  @AC29
  Scenario: C59 Unreadable hook input blocks the call and says why
    Given a repository with the example project settings
    And the role "engineer"
    When the hook receives "this is not JSON"
    Then the hook exits with code 2
    And the hook message mentions "could not read"

  @AC35
  Scenario: C110 Missing project settings block the call and say why
    Given a repository without project settings
    And the role "engineer"
    When the hook receives a write to "backend/src/app/main.py"
    Then the hook exits with code 2
    And the hook message mentions ".harness/project.toml"

  @AC29
  Scenario: An allowed write passes the hook
    Given a repository with the example project settings
    And the role "engineer"
    When the hook receives a write to "backend/src/app/main.py"
    Then the hook exits with code 0

  @AC29
  Scenario: A blocked write fails the hook with code 2
    Given a repository with the example project settings
    And the role "engineer"
    When the hook receives a write to ".github/workflows/ci.yml"
    Then the hook exits with code 2
    And the hook message mentions ".github/"
