Feature: A finding blocks only with evidence
  Spec 014 AC19 and AC16. Plan checks C65 to C68.

  @AC19
  Scenario: C65 A blocking finding that cites no rule, AC or decision record becomes non-blocking
    Given a blocking finding citing no rule
    When the harness admits it in round 1
    Then it is non-blocking
    And its note mentions "no rule"

  @AC19
  Scenario: C66 A bug claim without a repro becomes non-blocking
    Given a blocking bug finding citing "AC3" without a repro
    When the harness admits it in round 1
    Then it is non-blocking
    And its note mentions "repro"

  @AC19
  Scenario: C67 A low-confidence finding is always non-blocking
    Given a blocking finding citing "ADR 0004" with low confidence
    When the harness admits it in round 1
    Then it is non-blocking
    And its note mentions "low confidence"

  @AC19
  Scenario: A blocking finding with a rule and high confidence stays blocking
    Given a blocking finding citing "testing.md#Strict TDD"
    When the harness admits it in round 1
    Then it is blocking

  @AC16
  Scenario: C68 In round 2, a finding on lines the fixes did not touch becomes non-blocking
    Given a blocking finding citing "AC3" on "backend/src/app/words.py" line 40
    And the fixes changed "backend/src/app/words.py" lines 10 to 20
    When the harness admits it in round 2
    Then it is non-blocking
    And its note mentions "untouched"

  @AC16
  Scenario: C68 In round 2, a finding on changed lines stays blocking
    Given a blocking finding citing "AC3" on "backend/src/app/words.py" line 15
    And the fixes changed "backend/src/app/words.py" lines 10 to 20
    When the harness admits it in round 2
    Then it is blocking

  @AC16
  Scenario: C68 In round 2, a bug with a repro on untouched lines stays blocking
    Given a blocking bug finding citing "AC3" on "backend/src/app/words.py" line 40 with a repro
    And the fixes changed "backend/src/app/words.py" lines 10 to 20
    When the harness admits it in round 2
    Then it is blocking

  @AC16
  Scenario: C68 In round 2, a security finding on untouched lines stays blocking
    Given a blocking security finding citing "security.md" on "backend/src/app/words.py" line 40
    And the fixes changed "backend/src/app/words.py" lines 10 to 20
    When the harness admits it in round 2
    Then it is blocking
