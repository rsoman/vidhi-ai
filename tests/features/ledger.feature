Feature: One record of all findings, changed only by the harness
  Spec 002 AC22: all findings and their status are kept in one record on the PR that only the
  harness changes; an invalid change is refused. Plan checks C63 and C64.

  Background:
    Given a ledger with an open blocking finding "R1"

  @AC22
  Scenario Outline: C63 Allowed status moves are accepted
    When "R1" moves through "<moves>"
    Then "R1" has status "<final>"

    Examples:
      | moves                      | final     |
      | accepted                   | accepted  |
      | disputed, upheld           | upheld    |
      | disputed, dismissed        | dismissed |

  @AC32
  Scenario: A finding keeps the statuses it passed through, so metrics can count disputes
    When "R1" moves through "disputed, upheld, resolved"
    Then "R1" has status "resolved"
    And "R1" has history "open, disputed, upheld"
    And the history survives saving and reading the ledger

  @AC22
  Scenario: C63 A move that is not allowed is refused and changes nothing
    Given "R1" was dismissed
    When "R1" is moved to "open"
    Then the change is refused with a message mentioning "dismissed"
    And "R1" still has status "dismissed"

  @AC22
  Scenario: C63 Deferring a blocking finding is refused
    When "R1" is moved to "deferred"
    Then the change is refused with a message mentioning "Only the owner"

  @AC22
  Scenario: C63 A finding that breaks the schema is refused
    When a finding without an id is added
    Then the change is refused with a message mentioning "id"

  @AC22
  Scenario Outline: C63 A finding with a wrongly typed field is refused
    When a finding with "<field>" set to <value> is added
    Then the change is refused with a message mentioning "<field>"

    Examples:
      | field    | value |
      | blocking | "no"  |
      | bug      | 1     |
      | round    | true  |
      | evidence | 42    |

  @AC22
  Scenario: C63 A finding id that is not in the ledger is refused
    When "R9" is moved to "accepted"
    Then the change is refused with a message mentioning "R1"

  @AC22
  Scenario: C64 The first save creates the ledger comment
    Given a PR with no ledger comment
    When the ledger is saved
    Then the PR has 1 ledger comment

  @AC22
  Scenario: C64 Later saves update the same comment
    Given a PR with no ledger comment
    When the ledger is saved
    And "R1" is moved to "accepted"
    And the ledger is saved
    Then the PR has 1 ledger comment
    And the saved ledger shows "R1" as "accepted"

  @AC35
  Scenario: A ledger comment of another project is not used
    Given a PR with a ledger comment of project "other"
    When the ledger is saved
    Then the PR has 1 ledger comment for project "example"
