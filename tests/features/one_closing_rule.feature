@spec-069
Feature: One rule decides which issue a pull request belongs to

  @AC1
  Scenario: A gate comment on a PR with two closing lines acts on the lowest issue
    Given issues 7 and 9 are run by the pipeline
    And PR 12 has the description "Closes #9 then Closes #7"
    When an approver comments "/approve-spec" on PR 12
    Then issue 7 is queued and issue 9 is not

  @AC1
  Scenario: The totals, the weekly metrics and the export use the same issue
    Given PR 12 has the description "Closes #9 then Closes #7"
    When a run ends on PR 12
    Then the status comment of issue 7 counts 1 run
    And issue 9 has no status comment
    And the weekly metrics and the export read the description as issue 7

  @AC2
  Scenario Outline: A closing line shown as an example links nothing
    Given PR 12 has the description "<description>"
    Then PR 12 belongs to no issue
    And no PR closes issue 9

    Examples:
      | description       |
      | in a code block   |
      | in a hidden comment |

  @AC3
  Scenario Outline: A closing word in the middle of a sentence links nothing
    Given PR 12 has the description "<description>"
    Then PR 12 belongs to no issue
    And no PR closes issue 9

    Examples:
      | description          |
      | does not fix         |
      | built as planned     |

  @AC4
  Scenario: A number that is a PR or does not exist is skipped
    Given PR 5 has the description "nothing"
    And PR 12 has the description "Closes #5 then Closes #6 then Closes #9"
    Then PR 12 belongs to issue 9

  @AC5
  Scenario Outline: Starting an issue that has a shared PR stops and says why
    Given PR 12 has the description "Closes #9 then Closes #7"
    And issue 9 is <kind>
    When the owner <starts> issue 9
    Then issue 9 is told that PR 12 is worked on under issue 7, to carry on with "/run-next"
    And the team did not run

    Examples:
      | kind      | starts                |
      | a feature | labels ready          |
      | a bug     | labels ready          |
      | a feature | comments run-next on  |

  @AC5
  Scenario: An earlier closed PR of the issue does not hide the shared one
    Given PR 10 has the description "Closes #9" and was closed without merging
    And PR 12 has the description "Closes #9 then Closes #7"
    When the owner labels ready issue 9
    Then issue 9 is told that PR 12 is worked on under issue 7, to carry on with "/run-next"
    And the team did not run

  @AC5
  Scenario Outline: The same stop on the owner's computer
    Given PR 12 has the description "Closes #9 then Closes #7"
    And issue 9 is <kind>
    When the owner runs the <step> step for issue 9 on their computer
    Then issue 9 is told that PR 12 is worked on under issue 7, to carry on with "/vidhi:run 9"
    And the team did not run

    Examples:
      | kind      | step      |
      | a feature | spec      |
      | a bug     | bug       |
      | a bug     | bug-repro |

  @AC6
  Scenario Outline: A PR that is closed, merged or from a fork stops nothing
    Given PR 12 has the description "Closes #9 then Closes #7"
    And PR 12 is <state>
    When the owner labels ready issue 9
    Then the team starts the spec of issue 9

    Examples:
      | state       |
      | closed      |
      | merged      |
      | from a fork |

  @AC7
  Scenario Outline: A comment on a PR that moved to another issue gets an answer
    Given issue 9 is run by the pipeline
    And PR 12 has the description "Closes #9 then Closes #7"
    When an approver comments "<command>" on PR 12
    Then PR 12 is told that it is worked on under issue 7
    And issue 9 is not queued
    And PR 12 has no status comment

    Examples:
      | command       |
      | /approve-spec |
      | /run-next     |

  @AC7
  Scenario: Anyone else's comment gets no new reply
    Given issue 9 is run by the pipeline
    And PR 12 has the description "Closes #9 then Closes #7"
    When a stranger comments "/approve-spec" on PR 12
    Then PR 12 has no reply

  @AC7
  Scenario: Stopping the pipeline still reaches a shared PR
    Given issue 9 is running and PR 12 carries the pipeline's label
    And PR 12 has the description "Closes #9 then Closes #7"
    When the pipeline is switched off
    Then PR 12 no longer carries the pipeline's label

  @AC7
  Scenario: Stopping one issue leaves the label on the other issue's PR
    Given issues 7 and 9 are run by the pipeline
    And PR 12 has the description "Closes #9 then Closes #7"
    And PR 12 carries the pipeline's label
    When the owner labels ready issue 9
    Then PR 12 still carries the pipeline's label

  @AC7
  Scenario: A refused next run leaves the label on the other issue's PR
    Given issue 7 is run by the pipeline
    And issue 9 is running
    And PR 12 has the description "Closes #9 then Closes #7"
    And PR 12 carries the pipeline's label
    When GitHub refuses to start the next run of issue 9
    Then PR 12 still carries the pipeline's label

  @AC8
  Scenario: Every bug the PR fixes is marked built
    Given issues 15, 20 and 30 are bugs with page rows "15", "20" and "15 and 30"
    And PR 12 has the description "Closes #20 then Closes #15"
    When the page rows of PR 12 are marked
    Then the rows of "15" and "20" are built
    And the row of "15 and 30" is not, and PR 12 is told about issue 30

  @AC9
  Scenario: The weekly file shows only the counts of the PR's own issue
    Given PR 12 has the description "Closes #9 then Closes #7"
    And issue 7 has 2 questions and issue 9 has 5
    And the interview of issue 7 cost 1 and that of issue 9 cost 4
    When the weekly metrics read PR 12
    Then its row shows 2 issue questions
    And its row and its export lines hold only the figures of issue 7
