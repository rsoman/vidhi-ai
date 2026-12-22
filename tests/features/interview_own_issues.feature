@spec-044
Feature: The interview counts its tokens and cost only on the issues it created

  @AC1
  Scenario: An issue another run opened during the interview is left alone
    Given GitHub will give the interview the issues "41, 43"
    And another run opens the issues "39, 42, 99" during the interview
    When the interview runs
    Then only the issues "41, 43" get a run record

  @AC1
  Scenario Outline: In a terminal interview an issue can be created only through the command
    Given a terminal interview is running as the product owner
    When it calls the "<tool>" tool with: <command>
    Then the guard refuses the call
    And commenting, searching, listing and the harness command are still allowed
    And outside a terminal interview the same call is allowed

    Examples:
      | tool                     | command                                                                        |
      | Bash                     | gh issue create --title x --body y                                             |
      | Bash                     | gh api repos/acme/example/issues -f title=x -f body=y                          |
      | Bash                     | gh api -X POST repos/acme/example/issues --input issue.json                    |
      | Bash                     | gh api graphql -f query='mutation { createIssue(input: {}) { issue { id } } }' |
      | PowerShell               | gh issue create --title x --body y                                             |
      | mcp__github__create_issue | x                                                                             |

  @AC1
  Scenario Outline: A command that names the interview's account is refused
    Given a terminal interview is running as the product owner
    When it calls the "<tool>" tool with: <command>
    Then the guard refuses the call

    Examples:
      | tool       | command                                                   |
      | Bash       | rm "$VIDHI_ISSUE_ACCOUNT"                                 |
      | Bash       | VIDHI_ISSUE_ACCOUNT=other.json uv run harness-issue create |
      | PowerShell | Remove-Item $env:VIDHI_ISSUE_ACCOUNT                      |

  @AC2
  Scenario: Every own issue gets a run record, whatever was opened around it
    Given GitHub will give the interview the issues "41, 45"
    And another run opens the issues "40, 43, 50" during the interview
    When the interview runs
    Then only the issues "41, 45" get a run record
    And Claude Code was given an opened account of the interview
    And the command reported the issue 41 with its link

  @AC3
  Scenario: The lowest own issue holds the tokens and cost, never a lower one that is not its own
    Given another run opens the issues "40" during the interview
    And GitHub will give the interview the issues "43, 41, 42"
    When the interview runs
    Then the issue 41 holds the tokens and cost
    And the records on the issues "42, 43" name the issue 41 and hold nothing

  @AC4
  Scenario Outline: A request with no number back leaves no record anywhere
    Given a request to create an issue gets <answer>
    And another run opens the issues "50" during the interview
    When the interview runs
    Then no run record is posted
    And the command said to check the issue list before trying again, naming "<status>"

    Examples:
      | answer              | status |
      | a dropped connection | reach  |
      | a 422 answer        | 422    |
      | a 500 answer        | 500    |

  @AC4
  Scenario Outline: An account that lost its numbers leaves no record anywhere
    Given GitHub will give the interview the issues "41"
    And the account of the interview is then <damage>
    When the interview runs
    Then no run record is posted

    Examples:
      | damage  |
      | deleted |
      | emptied |
      | garbled |

  @AC4
  Scenario Outline: A request refused before it is sent counts as no issue created
    Given the command is asked to create an issue with <problem>
    When the interview runs
    Then no request was sent to GitHub
    And the command said the issue was not created
    And no run record is posted
    And the terminal says "No issue was created, so no run record was posted."

    Examples:
      | problem              |
      | an empty title       |
      | no GitHub token      |
      | bad project settings |

  @AC5
  Scenario: With no own issue known, one line says why when a request got no answer
    Given a request to create an issue gets a dropped connection
    When the interview runs
    Then one line says it could not tell which issues it created
    And that line gives the reason "a request to create an issue got no clear answer"

  @AC5
  Scenario: With no own issue known, one line says why when the account is missing
    Given GitHub will give the interview the issues "41"
    And the account of the interview is then deleted
    When the interview runs
    Then one line says it could not tell which issues it created
    And that line gives the reason "the account of what the interview did is missing or cannot be read"

  @AC5
  Scenario: Both reasons are given together
    Given a request to create an issue gets a dropped connection
    And the account of the interview is then garbled but keeps the unanswered request
    When the interview runs
    Then one line says it could not tell which issues it created
    And that line gives the reason "a request to create an issue got no clear answer"
    And that line gives the reason "the account of what the interview did is missing or cannot be read"

  @AC6
  Scenario: The weekly file gets nothing from an interview that knows none of its issues
    Given a request to create an issue gets a dropped connection
    When the interview runs
    Then the weekly file gets nothing from the interview

  @AC7
  Scenario Outline: Being unsure never changes the interview's result
    Given a request to create an issue gets a dropped connection
    And Claude Code ends with exit code <claude>
    When the interview runs
    Then the step ends with exit code <step>

    Examples:
      | claude | step |
      | 0      | 0    |
      | 3      | 1    |

  @AC7
  Scenario: An account that cannot be written never stops an issue being created
    Given GitHub will give the interview the issues "41"
    And the account of the interview cannot be written
    When the interview runs
    Then the command reported the issue 41 with its link
    And one line says it could not tell which issues it created
    And the step ends with exit code 0

  @AC8
  Scenario: Missing token numbers join the same line
    Given a request to create an issue gets a dropped connection
    And Claude Code reports no usage
    When the interview runs
    Then one line says it could not tell which issues it created
    And that line gives the reason "a request to create an issue got no clear answer"
    And that line gives the reason "Claude Code did not report both tokens and cost"
    And no other line says anything is unknown

  @AC9
  Scenario: With some issues known, only those get records
    Given GitHub will give the interview the issues "41"
    And a request to create an issue gets a dropped connection
    And another run opens the issues "39, 50" during the interview
    When the interview runs
    Then only the issues "41" get a run record
    And the issue 41 holds the tokens and cost

  @AC10
  Scenario: With some issues known, one line says one may be without a record
    Given GitHub will give the interview the issues "41"
    And a request to create an issue gets a dropped connection
    When the interview runs
    Then one line says an issue may be without a run record
    And that line gives the reason "a request to create an issue got no clear answer"

  @AC11
  Scenario: The closing line names the recorded issues and the holder
    Given GitHub will give the interview the issues "43, 41, 42"
    When the interview runs
    Then the terminal says "Run records posted on issues 41, 42, 43. Issue 41 holds the tokens and cost."

  @AC11
  Scenario: The closing line says when the tokens and cost are unknown
    Given GitHub will give the interview the issues "41, 42"
    And Claude Code reports no usage
    When the interview runs
    Then the terminal says "Run records posted on issues 41, 42. Issue 41 holds the tokens and cost: unknown"

  @AC12
  Scenario: When the holder's record cannot be posted, no issue holds the numbers
    Given GitHub will give the interview the issues "41, 42"
    And posting a record on the issue 41 fails
    When the interview runs
    Then only the issues "42" get a run record
    And the records on the issues "42" name the issue 41 and hold nothing
    And the terminal says "No run record on issue 41: GitHub said no. The interview will not post it again."
    And the terminal says "No issue holds the tokens and cost."
    And the closing line does not name the issue 41
    And the weekly file gets nothing from the interview

  @AC12
  Scenario: Another record that cannot be posted is left out of the closing line
    Given GitHub will give the interview the issues "41, 42, 43"
    And posting a record on the issue 42 fails
    When the interview runs
    Then the terminal says "Run records posted on issues 41, 43. Issue 41 holds the tokens and cost."
    And the terminal says "No run record on issue 42: GitHub said no. The interview will not post it again."
