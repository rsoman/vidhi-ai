Feature: Each project keeps its own data
  Spec 002 AC35: each project keeps its own settings and metrics; the harness never mixes data
  from two projects and stops clearly when a project's settings are missing.
  Plan checks C110 and C111.

  @AC35
  Scenario: C110 Project settings are read from the project's settings file
    Given a repository with the example project settings
    When the harness loads the project
    Then the project id is "example"
    And the repository is "acme/example"

  @AC35
  Scenario: C110 Missing settings stop with a clear message
    Given a repository without project settings
    When the harness loads the project
    Then loading fails with a message mentioning ".harness/project.toml"

  @AC35
  Scenario: C111 Markers of another project are ignored
    Given a comment with a review marker for project "example" and one for project "other"
    When the harness reads the review markers for project "example"
    Then it finds 1 marker
    And the marker has blocking "2"

  @AC35
  Scenario: A malformed marker is ignored
    Given a comment "<!-- harness-review v1 project=example blocking=two -->"
    When the harness reads the review markers for project "example"
    Then it finds 0 markers
