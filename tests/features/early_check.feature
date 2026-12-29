@spec-070
Feature: A broken new test is caught in the tests step
  The engineer runs the harness's own check of the new tests while the tests step is still working.
  It names what is wrong, posts nothing and changes nothing.

  Background:
    Given a PR with a spec of one criterion and a scenario tagged for it

  @AC1
  Scenario Outline: A new test that does not fail as it should is named with its reason
    Given a new test file "tests/test_new.py" whose test <behaviour>
    When the engineer runs the early check
    Then it ends with 1 and lists "tests/test_new.py::test_it: <reason>" under "To fix:"

    Examples:
      | behaviour                | reason                                              |
      | stops on a missing part  | not an expected failure (AttributeError)            |
      | already passes           | already passes; a new test must fail before the code exists |
      | is skipped               | skipped; a new test must run and fail               |

  @AC1
  Scenario: Every broken test is named in one run
    Given a new test file "tests/test_new.py" whose test stops on a missing part
    And a new test file "tests/test_passes.py" whose test already passes
    And a new test file "tests/test_skipped.py" whose test is skipped
    When the engineer runs the early check
    Then it ends with 1 and lists under "To fix:" a test of each of:
      | file                  |
      | tests/test_new.py     |
      | tests/test_passes.py  |
      | tests/test_skipped.py |

  @AC2
  Scenario: A criterion with no scenario and an unknown tag are named
    Given the spec also has a criterion with no scenario and one not testable by a scenario
    And a scenario tagged with a criterion the spec does not have
    And a new test file "tests/test_new.py" whose test fails an assertion
    When the engineer runs the early check
    Then it ends with 1 and names AC2 and the tag "@AC99" but not AC3

  @AC3
  Scenario: The early check and the check after the step name the same problems
    Given a new test file "tests/test_new.py" whose test already passes
    And the spec also has a criterion with no scenario and one not testable by a scenario
    When the engineer runs the early check
    And the tests step's own check runs on the same commit
    Then every problem the early check listed is in the comments of the step's check

  @AC4
  Scenario: Work with nothing wrong is said to be clean
    Given a new test file "tests/test_new.py" whose test fails an assertion
    When the engineer runs the early check
    Then it ends with 0 and says the commit is clean

  @AC5
  Scenario: A second early check is not stopped by files the first one left
    Given a new test file "tests/test_new.py" whose test fails an assertion
    When the engineer runs the early check
    And the engineer runs the early check
    Then it ends with 0 and says the commit is clean

  @AC5
  Scenario: The early check posts nothing and changes no file
    Given a new test file "tests/test_new.py" whose test already passes
    When the engineer runs the early check
    Then the PR has no new comment and no file differs from before

  @AC6
  Scenario: Work that is not committed is named and no test is run
    Given a new test file "tests/test_new.py" whose test fails an assertion
    And one file is changed and another added without committing them
    And any test run is noted
    When the engineer runs the early check
    Then it ends with 1, says "Commit or remove these first, then check again:" and names both
    And no test was run

  @AC6
  Scenario: Files git ignores and the settings folder are not work to commit
    Given a new test file "tests/test_new.py" whose test fails an assertion
    And a file git ignores and a changed file in the settings folder
    When the engineer runs the early check
    Then it ends with 0 and says the commit is clean

  @AC7
  Scenario Outline: Something that cannot be judged is named with what to do
    Given a new test file "tests/test_new.py" whose test fails an assertion
    And the spec also has a criterion with no scenario and one not testable by a scenario
    And <trouble>
    When the engineer runs the early check
    Then it ends with 2 and says "<said>" under "Not judged:" with "<advice>"
    And AC2 is still listed under "To fix:"

    Examples:
      | trouble                                | said                                      | advice                               |
      | containers are not available           | Containers are not available              | Do not change a test for this.       |
      | the install command fails              | The install command failed                | Do not change a test for this.       |
      | the settings for tests cannot be read  | could not be read                         | Do not change a test for this.       |
      | the whole check is out of time         | stopped after 0 seconds in all            | Do not change a test for this.       |
      | the test run uses too much memory      | used more than 4 GB of memory             | See whether this test causes it.     |
      | the report is never written            | No report for tests/test_new.py           | Do not change a test for this.       |
      | the install runs out of time           | stopped after                             | Do not change a test for this.       |
      | the install runs out of memory         | used more than 4 GB of memory             | Do not change a test for this.       |

  @AC7
  Scenario: A test that never ends names its file
    Given a new test file "tests/test_new.py" whose test never ends
    And a new test file "tests/test_passes.py" whose test already passes
    And the time limit for one test file is 2 seconds
    When the engineer runs the early check
    Then it ends with 2 and says "tests/test_new.py: The test run was stopped after 2 seconds." under "Not judged:" with "See whether this test causes it."
    And "tests/test_passes.py::test_it" is still listed under "To fix:"

  @AC7
  Scenario: A base commit that is not here is not judged
    Given a new test file "tests/test_new.py" whose test fails an assertion
    And the PR's base commit is not in the clone
    When the engineer runs the early check
    Then it ends with 2 and says "is not in this clone" under "Not judged:" with "Do not change a test for this."

  @AC7
  Scenario: A PR that cannot be read is not judged
    Given GitHub cannot be read
    When the engineer runs the early check
    Then it ends with 2 and says "GitHub is down" under "Not judged:" with "Do not change a test for this."

  @AC8
  Scenario: The harness runs its own early check for the container
    When the harness is asked outside the container to run the early check
    Then the command starts and asks for the sign-in it needs

  @AC8
  Scenario: Inside the container, committed work is sent to the harness
    Given a new test file "tests/test_new.py" whose test fails an assertion
    When the engineer asks for the early check from inside the container
    Then the harness is asked once, with the container's commits

  @AC8
  Scenario: The team's commands run closed off, and the harness runs the early check outside
    When the container asks for the early check
    Then the harness accepts it and takes the container's commits

  @AC8 @AC6
  Scenario: Inside the container, work that is not committed is named and nothing is sent
    Given one file is changed and another added without committing them
    When the engineer asks for the early check from inside the container
    Then it ends with 1, says "Commit or remove these first, then check again:" and names both
    And nothing was sent to the harness

  @AC9
  Scenario: The check after the step still fails when the early check was never run
    Given a new test file "tests/test_new.py" whose test stops on a missing part
    When the tests step's own check runs on the same commit
    Then the step fails and the PR says "Red check failed" with "test_it"
