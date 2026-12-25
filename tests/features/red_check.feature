Feature: New tests must fail for the right reason before anyone reviews them
  Spec 002 AC10: a mechanical check confirms every new test fails for the right reason (an
  assertion, or NotImplementedError from a stub) before the lead engineer spends tokens reviewing
  it. Ported from Vaikhari's red_check.feature (spec 014 AC10, plan checks C15 and C16). The tests
  run with the project's own runner command, in the minimal environment of a team run.

  @AC10
  Scenario Outline: Each new test is judged by how it fails
    Given a new test file "tests/test_new.py" whose test <behaviour>
    When the red check runs on the PR's new tests
    Then the red check <result>

    Examples:
      | behaviour                                   | result                                        |
      | fails an assertion                          | passes                                        |
      | hits a stub that raises NotImplementedError | passes                                        |
      | already passes                              | fails, naming "test_it" and "already passes"  |
      | fails on a missing import                   | fails, naming "test_new.py" and "error"       |
      | uses a fixture that does not exist          | fails, naming "test_it" and "error"           |
      | fails with a TypeError                      | fails, naming "test_it" and "TypeError"       |
      | is skipped                                  | fails, naming "test_it" and "skipped"         |

  @AC10
  Scenario: Only test files changed on the PR are run
    Given a test file "tests/test_old.py" that already passes, committed before the PR
    And a new test file "tests/test_new.py" whose test fails an assertion
    When the red check runs on the PR's new tests
    Then the red check passes

  @AC10
  Scenario: A PR with no new tests fails the red check
    When the red check runs on the PR's new tests
    Then the red check fails, naming "No new tests"

  @AC10
  Scenario: A test file with no runner that writes a report is named
    Given a new test file "other/test_new.py" whose test fails an assertion
    When the red check runs on the PR's new tests
    Then the red check fails, naming "other/test_new.py" and "no test folder"

  @AC10
  Scenario: The tests run without the owner's sign-in in their environment
    Given the owner's GITHUB_TOKEN is set
    And a new test file "tests/test_new.py" whose test fails unless GITHUB_TOKEN is unset
    When the red check runs on the PR's new tests
    Then the red check passes

  @AC10
  Scenario: A /tests run whose tests fail for the wrong reason fails the step
    Given a new test file "tests/test_new.py" whose test already passes
    And Claude finishes the tests step with the owner's approval
    When the owner runs "harness-step tests 7" in the repository
    Then the step fails, naming "already passes"
    And PR 7 has a comment mentioning "Red check failed"

  @AC10
  Scenario: A /tests run whose tests fail for the right reason passes the step
    Given a new test file "tests/test_new.py" whose test fails an assertion
    And Claude finishes the tests step with the owner's approval
    When the owner runs "harness-step tests 7" in the repository
    Then the step passes

  @AC10
  Scenario: In a test file the PR extends, only the new tests are judged
    Given a test file "tests/test_old.py" that already passes, committed before the PR
    And the PR adds a test "test_added" that fails an assertion to "tests/test_old.py"
    When the red check runs on the PR's new tests
    Then the red check passes

  @AC10
  Scenario: In a test file the PR extends, a new test that already passes is named
    Given a test file "tests/test_old.py" that already passes, committed before the PR
    And the PR adds a test "test_added" that already passes to "tests/test_old.py"
    When the red check runs on the PR's new tests
    Then the red check fails, naming "test_added"
    And the red check does not name "test_it"

  @AC10
  Scenario: A new test that shares its name with an old one in another class is still judged
    Given a test file "tests/test_classes.py" with class "TestOld" whose "test_it" passes, committed before the PR
    And the PR adds class "TestNew" whose "test_it" already passes to "tests/test_classes.py"
    When the red check runs on the PR's new tests
    Then the red check fails, naming "TestNew"
