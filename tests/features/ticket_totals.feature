@spec-067
Feature: The status comment shows a ticket's total runs, time, turns and estimated cost

  @AC1
  Scenario: Eight runs are added up in one line
    Given issue 3 has 7 earlier runs of 187 seconds, 23 turns and a cost of 0.26
    When a run of 191 seconds, 29 turns and a cost of 0.28 ends on 3
    Then 3 shows "8 runs, 25 min 0 s, 190 turns, estimated cost $2.10"
    And the status comment on 3 holds nothing else to see

  @AC1
  Scenario: A single run is written as one run
    When a run of 42 seconds, 16 turns and a cost of 0.26 ends on 3
    Then 3 shows "1 run, 42 s, 16 turns, estimated cost $0.26"

  @AC2
  Scenario: Every run of the ticket counts and a copy of a record does not
    Given PR 12 closes issue 3
    And PR 13 closes issue 3 and was closed without merging
    And issue 3 has the record of a terminal interview of 60 seconds that costs 0.10
    And PR 12 has a failed run, a stopped run and a repeated review
    And a record is quoted in a comment on 12 and copied by an outside account
    When a run of 60 seconds, 10 turns and a cost of 0.10 ends on 13
    Then 13 shows "5 runs, 5 min 0 s, 40 turns, estimated cost $0.50 (turns not known for 1 run). Blocking findings: code review 0."

  @AC3
  Scenario: The issue and every PR show the same line
    Given PR 11 closes issue 3
    And PR 12 closes issue 3
    And issue 3 has 1 earlier run of 60 seconds, 10 turns and a cost of 0.10
    And PR 11 has 1 earlier run of 60 seconds, 10 turns and a cost of 0.10
    When a run of 60 seconds, 10 turns and a cost of 0.10 ends on 12
    Then 3 shows "3 runs, 3 min 0 s, 30 turns, estimated cost $0.30"
    And 11 shows "3 runs, 3 min 0 s, 30 turns, estimated cost $0.30"
    And 12 shows "3 runs, 3 min 0 s, 30 turns, estimated cost $0.30"

  @AC4
  Scenario: A PR that closes two issues counts only for the lowest
    Given PR 12 closes issues 9 and 7
    And issue 7 has 1 earlier run of 60 seconds, 10 turns and a cost of 0.10
    And PR 12 has 1 earlier run of 60 seconds, 10 turns and a cost of 0.10
    When a run of 60 seconds, 10 turns and a cost of 0.10 ends on 9
    And a run of 60 seconds, 10 turns and a cost of 0.10 ends on 12
    Then 7 shows "3 runs, 3 min 0 s, 30 turns, estimated cost $0.30"
    And 12 shows "3 runs, 3 min 0 s, 30 turns, estimated cost $0.30"
    And 9 shows "1 run, 1 min 0 s, 10 turns, estimated cost $0.10"

  @AC4
  Scenario: A closing line that names a PR or a missing number is skipped
    Given PR 5 closes no issue
    And there is no number 6
    And PR 12 closes issues 7, 6 and 5
    And issue 7 has 1 earlier run of 60 seconds, 10 turns and a cost of 0.10
    When a run of 60 seconds, 10 turns and a cost of 0.10 ends on 12
    Then 7 shows "2 runs, 2 min 0 s, 20 turns, estimated cost $0.20"
    And 12 shows "2 runs, 2 min 0 s, 20 turns, estimated cost $0.20"

  @AC5
  Scenario Outline: A place outside any feature or bug shows its own runs
    Given PR 22 closes no issue
    When the "<step>" step's run ends on <place>
    Then <place> shows "1 run, 1 min 0 s, 10 turns, estimated cost $0.10<counts>"

    Examples:
      | step                | place | counts                              |
      | architecture-review | 20    |                                     |
      | onboard             | 21    |                                     |
      | review              | 22    | . Blocking findings: code review 0. |

  @AC6
  Scenario: Each run that ends is added, whether it succeeded, failed or was stopped
    When a run that ended "ok" ends on 30
    Then 30 shows "1 run, 1 min 0 s, 10 turns, estimated cost $0.10"
    When a run that ended "error" ends on 30
    Then 30 shows "2 runs, 2 min 0 s, 20 turns, estimated cost $0.20"
    When a run that ended "stuck" ends on 30
    Then 30 shows "3 runs, 3 min 0 s, 30 turns, estimated cost $0.30"

  @AC6
  Scenario: An automatic review reaches the issue's line at the next run
    Given PR 12 closes issue 3
    And issue 3 takes no writes
    When a run of 60 seconds, 10 turns and a cost of 0.10 ends on 12
    Then 12 shows "1 run, 1 min 0 s, 10 turns, estimated cost $0.10"
    And 3 has no totals line
    And the log says the status comment could not be written
    When issue 3 takes writes again
    And a run of 60 seconds, 10 turns and a cost of 0.10 ends on 3
    Then 3 shows "2 runs, 2 min 0 s, 20 turns, estimated cost $0.20"
    And 12 shows "2 runs, 2 min 0 s, 20 turns, estimated cost $0.20"

  @AC7
  Scenario: The line stays while the status changes and after the merge
    Given PR 12 closes issue 3
    When a run of 60 seconds, 10 turns and a cost of 0.10 ends on 12
    And the status of 3 and 12 changes to "Your turn."
    Then 3 shows "1 run, 1 min 0 s, 10 turns, estimated cost $0.10"
    And the status comment on 12 says "Your turn."
    And 12 shows "1 run, 1 min 0 s, 10 turns, estimated cost $0.10"
    When the status of 3 and 12 changes to "Reopen the issue or PR to go on."
    Then the status comment on 3 says "Reopen the issue or PR to go on."
    And 3 shows "1 run, 1 min 0 s, 10 turns, estimated cost $0.10"
    When PR 12 is merged
    And a run of 60 seconds, 10 turns and a cost of 0.10 ends on 12
    Then 3 shows "2 runs, 2 min 0 s, 20 turns, estimated cost $0.20"
    And 12 shows "2 runs, 2 min 0 s, 20 turns, estimated cost $0.20"
    And the status comment on 3 says "Reopen the issue or PR to go on."
    And the status comment on 12 says "Reopen the issue or PR to go on."

  @AC8
  Scenario: Costs are added exactly and rounded once
    Given issue 3 has 2 earlier runs of 60 seconds, 10 turns and a cost of 0.004
    When a run of 60 seconds, 10 turns and a cost of 0.004 ends on 3
    Then 3 shows "3 runs, 3 min 0 s, 30 turns, estimated cost $0.01"

  @AC9
  Scenario: Figures that are not known are named at the end of the line
    Given issue 3 has a run with all its figures
    And issue 3 has a run whose time is not known
    And issue 3 has a run whose turns are not known
    When a run whose turns and cost are not known ends on 3
    Then 3 shows "4 runs, 3 min 0 s, 20 turns, estimated cost $0.20 (time not known for 1 run, turns not known for 2 runs, cost not known for 1 run)"

  @AC9
  Scenario: A figure known for no run is left out and still named
    When a run whose cost is not known ends on 3
    Then 3 shows "1 run, 1 min 0 s, 10 turns (cost not known for 1 run)"

  @AC10
  Scenario: A run that used no Claude is counted without a note
    Given PR 12 closes issue 3
    And issue 3 has 1 earlier run of 60 seconds, 10 turns and a cost of 0.10
    And PR 12 has 1 earlier run of 60 seconds, 10 turns and a cost of 0.10
    When the harness marks product page rows as built on PR 12
    Then 3 shows "3 runs, 2 min 0 s, 20 turns, estimated cost $0.20"
    And 12 shows "3 runs, 2 min 0 s, 20 turns, estimated cost $0.20"

  @AC11
  Scenario: A ticket started before gets all its runs at its next one
    Given issue 3 has 6 earlier runs of 60 seconds, 10 turns and a cost of 0.10
    And PR 41 closes issue 40 and is merged
    And PR 41 has 2 earlier runs of 60 seconds, 10 turns and a cost of 0.10
    When a run of 60 seconds, 10 turns and a cost of 0.10 ends on 3
    Then 3 shows "7 runs, 7 min 0 s, 70 turns, estimated cost $0.70"
    And 40 has no totals line
    And 41 has no totals line

  @AC12
  Scenario: The old line stays when a PR's comments cannot be read
    Given PR 12 closes issue 3
    And PR 11 closes issue 3
    When a run of 60 seconds, 10 turns and a cost of 0.10 ends on 12
    And GitHub refuses the reading of the comments of 11
    And a run of 60 seconds, 10 turns and a cost of 0.10 ends on 12
    Then 3 shows "1 run, 1 min 0 s, 10 turns, estimated cost $0.10"
    And 12 shows "1 run, 1 min 0 s, 10 turns, estimated cost $0.10"
    And the log says the totals were not updated because GitHub refused 11
    And the run's result is unchanged

  @AC12
  Scenario: No line appears when the records cannot be read the first time
    Given PR 12 closes issue 3
    And PR 11 closes issue 3
    And GitHub refuses the reading of the comments of 11
    When a run of 60 seconds, 10 turns and a cost of 0.10 ends on 12
    Then 3 has no totals line
    And 12 has no totals line
    And the log says the totals were not updated because GitHub refused 11
    And the run's result is unchanged

  @AC13
  Scenario: An interview's issue without the cost names no missing cost
    Given issue 41 has the record of a terminal interview of 42 seconds that costs 0.50
    When the record of the same interview on 42, naming 41, is posted
    Then 42 shows "1 run, 42 s (turns not known for 1 run)"

  @AC13
  Scenario: No cost is named as missing when no record holds it
    When the record of the same interview on 42, naming 41, is posted
    Then 42 shows "1 run, 42 s (turns not known for 1 run)"
    And 41 has no totals line
