Feature: Run records and findings exported for evals
  Spec 002 AC45: one command exports a project's run records and findings as JSON Lines, one line
  per run and one per finding, with the owner's judgements, reading GitHub only. A PR with no
  records adds no lines; a malformed record is skipped and counted, never guessed.

  Background:
    Given the example project with owner "the-owner"

  @AC45
  Scenario: Each run and each finding becomes one line
    Given PR 12 has a run record "role=engineer step=implement round=1 outcome=ok turns=5"
    And PR 12 has a run record "role=lead-engineer step=review round=1 outcome=ok turns=3"
    And PR 12 has finding "R1" left open
    And PR 12 has finding "R2" left open
    When the export runs
    Then the export has 2 run lines and 2 finding lines
    And every line names project "example" and PR 12

  @AC45
  Scenario: A run line carries every field of its record, with encoded values read back
    Given PR 12 has a run record "role=engineer step=implement round=1 outcome=ok models=claude-a%2Cclaude-b command=claude%20-p%20%27%2Fvidhi%3Aimplement%2012%27 prompt=%2Fvidhi%3Aimplement%2012"
    When the export runs
    Then the run line has role "engineer", step "implement", outcome "ok"
    And the run line has models "claude-a,claude-b" and prompt "/vidhi:implement 12"

  @AC45
  Scenario: Finding lines carry the owner's judgements
    Given PR 12 has finding "R1" moved through "disputed, upheld"
    And PR 12 has finding "R2" moved through "disputed, dismissed"
    And PR 12 has finding "R3" left open
    And PR 12 has finding "R4" left open
    And "the-owner" commented "valid R3" on PR 12
    And "the-owner" commented "block R4" on PR 12
    And "someone-else" commented "invalid R1" on PR 12
    When the export runs
    Then finding "R1" has judgements "upheld"
    And finding "R2" has judgements "dismissed"
    And finding "R3" has judgements "valid"
    And finding "R4" has judgements "made blocking"

  @AC45
  Scenario: The owner's later word replaces an earlier one
    Given PR 12 has finding "R1" left open
    And "the-owner" commented "valid R1" on PR 12
    And "the-owner" commented "invalid R1" on PR 12
    When the export runs
    Then finding "R1" has judgements "invalid"

  @AC45
  Scenario: A PR with no records adds no lines
    Given PR 12
    And PR 13 has a run record "role=engineer step=implement round=1 outcome=ok"
    When the export runs
    Then the export has 1 run lines and 0 finding lines
    And no line names PR 12

  @AC45
  Scenario: A malformed run record is skipped and counted
    Given PR 12 has a run record "role=engineer step=implement round=one outcome=ok"
    And PR 12 has a run record "role=engineer step=implement round=1 outcome=ok"
    When the export runs
    Then the export has 1 run lines and 0 finding lines
    And the export says it skipped 1 malformed record

  @AC45
  Scenario: A malformed ledger is skipped and counted
    Given PR 12 has a broken ledger
    When the export runs
    Then the export has 0 run lines and 0 finding lines
    And the export says it skipped 1 malformed record

  @AC45 @AC35
  Scenario: Records of untrusted accounts or other projects are left out, not counted
    Given PR 12 has a run record "role=engineer step=implement round=1 outcome=ok turns=5" by "someone-else"
    And PR 12 has a "run" summary "role=engineer step=implement round=1 outcome=ok" by "acme-team[bot]" for project "other"
    When the export runs
    Then the export has 0 run lines and 0 finding lines
    And the export says it skipped 0 malformed records

  @AC45
  Scenario: The export only reads from GitHub
    Given GitHub has 3 pull requests
    When the export runs against GitHub
    Then every request to GitHub was a read
    And the export has 0 run lines and 0 finding lines

  @AC45
  Scenario: A failed export leaves the old file in place
    Given an existing export file
    And GitHub answers 401
    When the export runs against GitHub
    Then the export exits with code 1 and says "refused the token"
    And the export file is unchanged
