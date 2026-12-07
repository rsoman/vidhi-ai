Feature: The findings loop stops when it goes round in circles
  Spec 014 AC20 and AC21. Plan checks C69 to C71.

  @AC20
  Scenario: C69 An accepted bug is resolved when its new test failed before the fix
    Given a repository where a fix commit adds a test that fails on the commit before
    When the harness checks the regression test for the fix
    Then the regression check passes

  @AC20
  Scenario: C69 An accepted bug is not resolved when its test also passed before the fix
    Given a repository where a fix commit adds a test that also passes on the commit before
    When the harness checks the regression test for the fix
    Then the regression check fails with a message mentioning "passed before the fix"

  @AC20
  Scenario: C69 A test path that leaves the repository is refused
    Given a repository where a fix commit adds a test that fails on the commit before
    When the harness checks the regression test "pkg/../../outside.py" for the fix
    Then the regression check fails with a message mentioning "inside the repository"

  @AC20
  Scenario: C69 A test file missing at the fix commit gives a message, not a crash
    Given a repository where a fix commit adds a test that fails on the commit before
    When the harness checks the regression test "pkg/test_missing.py" for the fix
    Then the regression check fails with a message mentioning "not in the fix commit"

  @AC20
  Scenario: C69 Resolving a bug finding without a regression check is refused
    Given a ledger with an accepted bug finding "Q1"
    When "Q1" is moved to "resolved" without a regression check
    Then the change is refused with a message mentioning "regression test"

  @AC21
  Scenario: C70 A fix that reverts lines an earlier fix added stops the loop
    Given a repository with a first fix that adds the line "return cached_value"
    And a second fix that removes the line "return cached_value"
    When the harness checks the fixes for oscillation
    Then the loop stops with a message mentioning "return cached_value"

  @AC21
  Scenario: C70 Fixes that do not undo each other do not stop the loop
    Given a repository with a first fix that adds the line "return cached_value"
    And a second fix that adds the line "log.info(value)"
    When the harness checks the fixes for oscillation
    Then the loop does not stop

  @AC21
  Scenario: C71 A new finding matching a resolved one stops the loop
    Given a ledger where "R1" citing "AC3" on "app.py" lines 10 to 12 is resolved
    When a new finding citing "AC3" on "app.py" line 11 is checked
    Then the loop stops with a message mentioning "R1"

  @AC21
  Scenario: C71 A new finding on another file does not stop the loop
    Given a ledger where "R1" citing "AC3" on "app.py" lines 10 to 12 is resolved
    When a new finding citing "AC3" on "other.py" line 11 is checked
    Then the loop does not stop
