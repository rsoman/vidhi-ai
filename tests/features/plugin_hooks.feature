Feature: The plugin's hooks keep team steps inside a role and give agents the always-on rules
  Spec 001 AC9 (always-on rules in every agent run, never in the owner's own sessions) and AC29
  (a team step started without a team role refuses to run and says how to start it). ADR 0001
  section 2: a UserPromptExpansion hook on the vidhi: commands, a SessionStart hook for the rules.

  @AC29
  Scenario: A team step typed in a person's own session is refused
    Given a repository with the example project settings
    And no role
    When the hook receives the command "vidhi:spec" with "12"
    Then the hook exits with code 2
    And the hook message mentions "harness-step spec 12"

  @AC29
  Scenario: The same step inside a harness-step run expands
    Given a repository with the example project settings
    And the role "product-owner"
    When the hook receives the command "vidhi:spec" with "12"
    Then the hook exits with code 0

  @AC29
  Scenario: The owner's own run command expands without a role
    Given a repository with the example project settings
    And no role
    When the hook receives the command "vidhi:run" with "12"
    Then the hook exits with code 0

  @AC29
  Scenario: A team member cannot start the owner's run command
    Given a repository with the example project settings
    And the role "engineer"
    When the hook receives the command "vidhi:run" with "12"
    Then the hook exits with code 2
    And the hook message mentions "owner's own session"

  @AC29
  Scenario: Another plugin's command is not the harness's business
    Given a repository with the example project settings
    And no role
    When the hook receives the command "other-plugin:deploy" with "prod"
    Then the hook exits with code 0

  @AC9
  Scenario: An agent run starts with the always-on rules
    Given a repository with the example project settings
    And the generic always-on rules say "No em dashes and no emojis."
    And the role "engineer"
    When a session starts
    Then the hook exits with code 0
    And the session context contains "No em dashes and no emojis."

  @AC9
  Scenario: The project adds to the always-on rules
    Given a repository with the example project settings
    And the generic always-on rules say "No em dashes and no emojis."
    And the project's always-on extra says "British spelling."
    And the role "engineer"
    When a session starts
    Then the session context contains "No em dashes and no emojis."
    And the session context contains "British spelling."

  @AC9
  Scenario: The owner's own session gets no harness rules
    Given a repository with the example project settings
    And the generic always-on rules say "No em dashes and no emojis."
    And no role
    When a session starts
    Then the hook exits with code 0
    And the session context is empty

  @AC9
  Scenario: An agent run without the always-on rules does not start quietly
    Given a repository with the example project settings
    And no generic rules folder
    And the role "engineer"
    When a session starts
    Then the hook exits with code 2
    And the hook message mentions "always-on"

  @AC29
  Scenario: Without a role, unreadable hook input lets the person's session go on
    Given a repository with the example project settings
    And no role
    When the hook receives "this is not JSON"
    Then the hook exits with code 0

  @AC29
  Scenario: Every session start makes sure the guard's launcher is installed
    Given a repository with the example project settings
    And no role
    When a session starts
    Then the launcher was checked

  @AC29
  Scenario: A launcher that cannot be installed is reported, not skipped
    Given a repository with the example project settings
    And the launcher install fails with "uv pip install failed: no network"
    And no role
    When a session starts
    Then the hook exits with code 2
    And the hook message mentions "no network"
