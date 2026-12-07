Feature: Generic rules that a project can replace or extend
  Spec 001 AC5 to AC8 and AC10; ADR 0001 section 4. Generic rules live in the plugin's rules/
  folder: core/ for every role, roles/<role>.md for one role, stack/<name>.md for the
  languages and frameworks a project names (its stack). A project's .harness/rules/ uses the same names: <name>.md replaces
  the generic rule, <name>.extra.md is added after it.

  Background:
    Given generic rules "core/testing.md", "core/writing.md", "roles/engineer.md", "roles/qa.md", "stack/python.md" and "stack/typescript-react.md"

  @spec001_AC5
  Scenario: A role gets the core rules, its own role rule and the project's stack
    Given the project names the stack "python"
    When the rules for "engineer" are resolved
    Then the rules are "core/testing.md", "core/writing.md", "roles/engineer.md" and "stack/python.md" in that order
    And every rule comes from "generic"

  @spec001_AC6
  Scenario: A project rule with the same name replaces the generic one
    Given the project names the stack "python"
    And the project rule "core/testing.md" says "Project testing rules"
    When the rules for "engineer" are resolved
    Then the rule "core/testing.md" comes from "project"
    And the text of "core/testing.md" is "Project testing rules"

  @spec001_AC6
  Scenario: A project extra rule is added after the generic one
    Given the project names the stack "python"
    And the project rule "core/testing.extra.md" says "Also run the e2e suite"
    When the rules for "engineer" are resolved
    Then the rule "core/testing.md" comes from "generic + project extra"
    And the text of "core/testing.md" ends with "Also run the e2e suite"

  @spec001_AC6
  Scenario: A project can add a language the harness does not ship
    Given the project names the stack "python, go"
    And the project rule "stack/go.md" says "Go rules"
    When the rules for "engineer" are resolved
    Then the rule "stack/go.md" comes from "project"

  @spec001_AC6
  Scenario: A language with no rule anywhere stops with a clear message
    Given the project names the stack "rust"
    When the rules for "engineer" are resolved
    Then resolving fails with a message mentioning "stack/rust.md"

  @spec001_AC7
  Scenario: Replacing and extending the same rule stops with a message naming it
    Given the project names the stack "python"
    And the project rule "core/testing.md" says "Replace"
    And the project rule "core/testing.extra.md" says "Extend"
    When the rules for "engineer" are resolved
    Then resolving fails with a message mentioning "core/testing"

  @spec001_AC8
  Scenario: The printed rules name where each one came from
    Given the project names the stack "python"
    And the project rule "core/testing.md" says "Project testing rules"
    When the rules for "engineer" are printed
    Then the output has the heading "core/testing.md (project)"
    And the output has the heading "core/writing.md (generic)"

  @spec001_AC10
  Scenario: The rules hash changes when a project rule changes
    Given the project names the stack "python"
    When the rules for "engineer" are resolved twice with a project rule edited in between
    Then the two hashes differ

  @spec001_AC10
  Scenario: The rules hash is stable for the same rules
    Given the project names the stack "python"
    When the rules for "engineer" are resolved twice
    Then the two hashes are equal

  @spec001_AC6
  Scenario: A project extra with no generic rule to extend stops with a clear message
    Given the project names the stack "python"
    And the project rule "core/security.extra.md" says "Never log tokens"
    When the rules for "engineer" are resolved
    Then resolving fails with a message mentioning "core/security.md"

  @spec001_AC6
  Scenario: A role rule that exists only in the project is used for that role only
    Given the project names the stack "python"
    And the project rule "roles/designer.md" says "Designer rules"
    When the rules for "designer" are resolved
    Then the rule "roles/designer.md" comes from "project"
    And the rule "roles/engineer.md" is not included

  @spec001_AC8
  Scenario: A missing generic rules folder stops instead of giving no rules
    Given the generic rules folder does not exist
    When the rules for "engineer" are resolved
    Then resolving fails with a message mentioning "generic rules"
