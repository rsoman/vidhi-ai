@spec-050
Feature: Each run record shows time, turns and estimated cost
  The owner reads the figures in the first line of a run record, without opening the comment source.

  @AC1
  Scenario: A run on GitHub shows its figures directly after the outcome
    Given a run that reports 16 turns, a cost of 0.2612 and takes 42 seconds
    When "review" runs on GitHub
    Then the first line holds "ok. 42 s, 16 turns, estimated cost $0.26." and then the link to the run

  @AC2
  Scenario Outline: A time is written in seconds, minutes or hours
    When a run record is written for <seconds> seconds, no turns and no cost
    Then the first line is "Run record: Review the code, round 1 by lead-engineer, ok. <figures>."

    Examples:
      | seconds | figures      |
      | 59      | 59 s         |
      | 60      | 1 min 0 s    |
      | 3599    | 59 min 59 s  |
      | 3600    | 1 h 0 min 0 s |
      | 3725    | 1 h 2 min 5 s |

  @AC3
  Scenario Outline: One turn and more turns
    When a run record is written for 42 seconds, <turns> turns and no cost
    Then the first line is "Run record: Review the code, round 1 by lead-engineer, ok. 42 s, <figures>."

    Examples:
      | turns | figures  |
      | 1     | 1 turn   |
      | 16    | 16 turns |

  @AC4
  Scenario: The cost is in US dollars with two decimals
    When a run record is written for 42 seconds, 16 turns and a cost of 1.5
    Then the first line is "Run record: Review the code, round 1 by lead-engineer, ok. 42 s, 16 turns, estimated cost $1.50."

  @AC5
  Scenario Outline: A known cost below one cent never reads as zero
    When a run record is written for 42 seconds, 16 turns and a cost of <cost>
    Then the first line is "Run record: Review the code, round 1 by lead-engineer, ok. 42 s, 16 turns, estimated cost <written>."

    Examples:
      | cost    | written          |
      | 0.007   | less than $0.01  |
      | 0.004   | less than $0.01  |
      | 0.00001 | less than $0.01  |
      | 0.01    | $0.01            |

  @AC6
  Scenario Outline: A figure that is zero or not known has no entry
    When a run record is written where <case>
    Then the first line is "Run record: Review the code, round 1 by lead-engineer, ok. <figures>."

    Examples:
      | case                                    | figures                          |
      | 42 seconds, 16 turns and no cost        | 42 s, 16 turns                   |
      | 0 seconds, 16 turns and a cost of 0.26  | 16 turns, estimated cost $0.26   |
      | the turns are zero                      | 42 s, estimated cost $0.26       |
      | the turns are not counted               | 42 s, estimated cost $0.26       |
      | the usage is not known                  | 42 s                             |
      | the numbers are held on another issue   | 42 s                             |

  @AC6
  Scenario: A terminal interview whose cost is not known shows the time only
    Given a terminal interview of 90 seconds whose cost is not known
    When it creates issues 41 and 42
    Then the record on issue 41 has the first line "Run record: Write the issue, round 1 by product-owner, ok. 1 min 30 s. Used a subscription."
    And the record on issue 42 has the first line "Run record: Write the issue, round 1 by product-owner, ok. 1 min 30 s. Used a subscription."

  @AC7
  Scenario: Marking page rows as built shows no figures
    When the harness marks page rows as built
    Then the first line is "Run record: Mark the product pages, round 1 by harness, ok. No Claude run. No row changed."
    And a run record for 42 seconds, 16 turns and a cost of 0.2612 shows "42 s, 16 turns, estimated cost $0.26"

  @AC7
  Scenario: A step stopped because the plugin did not load shows no figures
    Given the plugin does not load
    When the review step is started
    Then the first line is "Run record: Review the code, round 1 by lead-engineer, error. Used a subscription. The harness's plugin did not load, so the team did not run."
    And a run record for 42 seconds, 16 turns and a cost of 0.2612 shows "42 s, 16 turns, estimated cost $0.26"

  @AC8
  Scenario: A run that reaches its turn limit shows every figure it reported
    Given a run that reaches its turn limit after 300 seconds, 60 turns and a cost of 2
    When "implement" runs on the owner's computer
    Then the first line is "Run record: Write the code, round 1 by engineer, stuck. 5 min 0 s, 60 turns, estimated cost $2.00. Used a subscription."

  @AC9
  Scenario: A run on GitHub and one on the computer write the figures the same way
    Given a run that reports 16 turns, a cost of 0.2612 and takes 42 seconds
    When "review" runs on GitHub and on the owner's computer
    Then both first lines hold "ok. 42 s, 16 turns, estimated cost $0.26."

  @AC10
  Scenario: A terminal interview shows its cost only on the record that holds it
    Given a terminal interview of 90 seconds that costs 0.30
    When it creates issues 41 and 42
    Then the record on issue 41 has the first line "Run record: Write the issue, round 1 by product-owner, ok. 1 min 30 s, estimated cost $0.30. Used a subscription."
    And the record on issue 42 has the first line "Run record: Write the issue, round 1 by product-owner, ok. 1 min 30 s. Used a subscription."

  @AC11
  Scenario Outline: The hidden part is the same as before
    When a run record is written where <case>
    Then the first line is "Run record: Review the code, round 1 by lead-engineer, ok. <figures>."
    And the hidden part holds the usage "<usage>"

    Examples:
      | case                                  | figures                              | usage                                                                          |
      | 42 seconds, 16 turns and a cost of 0.2612 | 42 s, 16 turns, estimated cost $0.26 | turns=16 duration_s=42 in=1 out=1 cache_read=0 cache_write=0 est_usd=0.2612 |
      | the usage is not known                | 42 s                                 | duration_s=42 usage=unknown                                                    |
      | the numbers are held on another issue | 42 s                                 | duration_s=42 usage_on=41                                                      |

  @AC12
  Scenario: The weekly metrics and the export give the same result with and without the figures
    Given a PR whose run records have the figures
    And the same PR with records that do not have them
    When the weekly metrics and the export run over each
    Then both give the same rows and the same export lines

  @AC12
  Scenario: The export reports a damaged record with figures like one without
    Given a damaged run record that has the figures
    And the same damaged record without them
    When the weekly metrics and the export run over each
    Then both give the same rows and the same export lines
    And each export skips 1 malformed record

  @AC12
  Scenario: Every check reads the same record with and without the figures
    Given a PR whose run records have the figures
    And the same PR with records that do not have them
    Then reading each gives the same records

  @AC12
  Scenario: Starting a step again gives the same round number
    Given a PR with 1 earlier "review" record that has the figures
    And the same PR with records that do not have them
    When "review" is started again on each
    Then both new records have round 2

  @AC12
  Scenario: The fix round limit is the same
    Given a PR with 2 earlier "fix" records that have the figures
    And the same PR with records that do not have them
    When "fix" is started again on each
    Then both are refused the same way and labelled "ai:stuck"

  @AC12
  Scenario: Version 0.2.0 reads a record with the figures
    Given a run that reports 16 turns, a cost of 0.2612 and takes 42 seconds
    When "review" runs on GitHub in a public repository
    Then the first line holds "ok. 42 s, 16 turns, estimated cost $0.26." and then the link to the run
    And version 0.2.0's pattern for a whole record matches the record
