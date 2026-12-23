Feature: The weekly metrics file
  Spec 002 AC32 to AC35: one row per PR with who built it, lead time, size, findings and how they
  were judged, CI first pass, rework, AI time, tokens and estimated cost; a failed run leaves the
  old file in place; finding kinds seen on 3 or more PRs are listed. Plan checks C72 to C100.

  Background:
    Given the example project with owner "the-owner"

  # Positive

  @AC32
  Scenario: C73 A merged AI PR becomes one row with lead time and size
    Given PR 12 labelled "owner:ai" opened "2026-12-01T10:00:00Z" and merged "2026-12-01T13:30:00Z" with 120 additions and 30 deletions
    When the metrics run
    Then row 12 has owner "ai", state "merged", lead_time_hours "3.5", changed_lines "150"

  @AC32
  Scenario: C74 Rows are sorted by PR number
    Given PRs 7, 3 and 12
    When the metrics run
    Then the rows are PRs 3, 7, 12

  @AC32
  Scenario: C75 Review summary lines give review runs and the first round's findings
    Given PR 12 has a "review" summary "blocking=2 nonblocking=3" by "acme-team[bot]"
    And PR 12 has a "review" summary "blocking=0 nonblocking=1" by "acme-team[bot]"
    When the metrics run
    Then row 12 has review_runs "2", blocking_first "2", nonblocking_first "3"

  @AC32
  Scenario: C76 Findings are judged from the ledger and the owner's word
    Given PR 12 has finding "R1" moved through "accepted, resolved"
    And PR 12 has finding "R2" moved through "disputed, dismissed"
    And PR 12 has finding "R3" left open
    And PR 12 has finding "R4" left open
    And "the-owner" commented "valid R3" on PR 12
    When the metrics run
    Then row 12 has findings_valid "2", findings_invalid "1", findings_unjudged "1"

  @AC32
  Scenario: Findings of QA count whatever letter they have
    Given PR 12 has finding "Q1" left open
    And PR 12 has finding "S1" left open
    And PR 12 has finding "D1" left open
    And "the-owner" commented "valid S1" on PR 12
    When the metrics run
    Then row 12 has findings_valid "1", findings_unjudged "2"

  @AC32
  Scenario: C77 Escaped defects are counted on the PR they came from
    Given PR 12
    And an issue labelled "escaped-defect" says "Found in production. Defect from #12"
    When the metrics run
    Then row 12 has escaped_defects "1"

  @AC32
  Scenario: C78 Run records give AI runs, turns per role and AI time
    Given PR 12 has a run record "role=engineer step=implement round=1 outcome=ok turns=20 duration_s=300"
    And PR 12 has a run record "role=lead-engineer step=review round=1 outcome=ok turns=10 duration_s=1500"
    When the metrics run
    Then row 12 has ai_runs "2", turns_eng "20", turns_lead "10", ai_duration_min "30.0"

  @AC32
  Scenario: C79 Token fields fill the per-role and per-step columns, cache share and cost
    Given PR 12 has a run record "role=engineer step=implement round=1 outcome=ok in=100 out=50 cache_read=800 cache_write=100 est_usd=0.1000"
    And PR 12 has a run record "role=lead-engineer step=review round=1 outcome=ok in=100 out=20 cache_read=0 cache_write=0 est_usd=0.0200"
    When the metrics run
    Then row 12 has tokens_eng "1050", tokens_lead "120", tokens_implement "1050", tokens_review "120"
    And row 12 has cache_read_share "0.73", est_usd_total "0.1200"

  @AC32
  Scenario: C80 Only rework runs count as rework
    Given PR 12 has a run record "role=lead-engineer step=review round=1 outcome=ok in=100 out=0 cache_read=0 cache_write=0 est_usd=1.0000"
    And PR 12 has a run record "role=engineer step=fix round=1 outcome=ok in=10 out=0 cache_read=0 cache_write=0 est_usd=0.1000"
    And PR 12 has a run record "role=lead-engineer step=review round=2 outcome=ok in=20 out=0 cache_read=0 cache_write=0 est_usd=0.2000"
    And PR 12 has a run record "role=engineer step=implement round=1 outcome=stuck in=30 out=0 cache_read=0 cache_write=0 est_usd=0.3000"
    When the metrics run
    Then row 12 has tokens_rework "60", est_usd_rework "0.6000", fix_rounds "1"

  @AC32
  Scenario: C81 The number of ACs in the PR's spec, for tokens per AC
    Given PR 12 changes a spec listing AC1 to AC7
    And PR 13
    When the metrics run
    Then row 12 has ac_count "7"
    And row 13 has ac_count ""

  @AC32
  Scenario: C82 Every harness version seen on the PR, in first-seen order
    Given PR 12 has a run record "role=engineer step=implement round=1 outcome=ok harness=bbb222"
    And PR 12 has a run record "role=lead-engineer step=review round=1 outcome=ok harness=aaa111"
    And PR 12 has a run record "role=engineer step=fix round=1 outcome=ok harness=bbb222"
    When the metrics run
    Then row 12 has harness_versions "bbb222 aaa111"

  @AC32
  Scenario: C83 An older run record without tokens still counts, with token columns empty
    Given PR 12 has a run record "role=engineer step=implement round=1 outcome=ok turns=5 duration_s=60"
    When the metrics run
    Then row 12 has ai_runs "1", turns_eng "5", tokens_eng "", tokens_implement "", est_usd_total ""

  @AC32
  Scenario: C84 CI passed first time when every check on the first commit passed
    Given the first commit of PR 12 has checks "success, skipped, neutral"
    When the metrics run
    Then row 12 has ci_first_pass "true"

  @AC32
  Scenario: C85 Commits after the first review summary are rework commits
    Given PR 12 has 3 commits before the first review summary and 2 after
    When the metrics run
    Then row 12 has rework_commits "2"

  @AC32
  Scenario: C86 Test review and QA lines fill their columns
    Given PR 12 has a "test-review" summary "blocking=1 nonblocking=0" by "acme-team[bot]"
    And PR 12 has a "qa" summary "blocking=2 nonblocking=1" by "acme-team[bot]"
    And PR 12 has a "qa" summary "blocking=0 nonblocking=0" by "acme-team[bot]"
    When the metrics run
    Then row 12 has test_review_blocking_first "1", qa_runs "2", qa_blocking_first "2"

  @AC32
  Scenario: C87 Triage replies and the owner's dispute decisions are counted
    Given PR 12 has finding "R1" moved through "accepted"
    And PR 12 has finding "R2" moved through "accepted, resolved"
    And PR 12 has finding "R3" moved through "disputed, upheld, resolved"
    And PR 12 has finding "R4" moved through "disputed, dismissed"
    When the metrics run
    Then row 12 has findings_accepted "2", findings_rejected "2", disputes_upheld "1", disputes_dismissed "1"

  @AC34
  Scenario: C72 Finding kinds seen on 3 or more PRs are listed for the monthly clean-up
    Given PRs 3, 7 and 12 each have a finding citing "B3"
    And PRs 3 and 7 each have a finding citing "B7"
    When the metrics run
    Then the run lists finding kind "B3" on 3 PRs
    And the run does not list finding kind "B7"

  @AC35
  Scenario: C111 Markers of another project are ignored
    Given PR 12 has a "review" summary "blocking=2 nonblocking=0" by "acme-team[bot]" for project "other"
    When the metrics run
    Then row 12 has review_runs "0", blocking_first ""

  # Negative

  @AC33
  Scenario: C88 Without a GitHub token the run stops and the file is unchanged
    Given an existing metrics file
    And no GITHUB_TOKEN is set
    When the metrics command runs
    Then it exits with code 2 and says "Set GITHUB_TOKEN"
    And the metrics file is unchanged

  @AC33
  Scenario: Without the owner's login the run stops, since findings cannot be judged
    Given an existing metrics file
    And HARNESS_OWNER is not set
    When the metrics command runs
    Then it exits with code 2 and says "Set HARNESS_OWNER"
    And the metrics file is unchanged

  @AC33
  Scenario: C89 A refused token stops the run and the file is unchanged
    Given an existing metrics file
    And GitHub answers 401
    When the metrics run against GitHub
    Then it exits with code 1 and says "refused the token"
    And the metrics file is unchanged

  @AC33
  Scenario Outline: C90 A rate limit stops the run, says when it resets, and the file is unchanged
    Given an existing metrics file
    And GitHub answers <status> with rate limit headers
    When the metrics run against GitHub
    Then it exits with code 1 and says "resets at"
    And the metrics file is unchanged

    Examples:
      | status |
      | 429    |
      | 403    |

  @AC32
  Scenario: C91 A malformed summary line is ignored
    Given PR 12 has a "review" summary "blocking=two nonblocking=1" by "acme-team[bot]"
    When the metrics run
    Then row 12 has review_runs "0", blocking_first ""

  @AC32
  Scenario: C92 Only the owner's word judges a finding
    Given PR 12 has finding "R1" left open
    And "someone-else" commented "valid R1" on PR 12
    When the metrics run
    Then row 12 has findings_valid "0", findings_unjudged "1"

  @AC32
  Scenario: C93 A summary line from an untrusted account is ignored
    Given PR 12 has a "review" summary "blocking=2 nonblocking=0" by "someone-else"
    And PR 12 has a run record "role=engineer step=implement round=1 outcome=ok turns=5" by "someone-else"
    When the metrics run
    Then row 12 has review_runs "0", ai_runs "0"

  @AC32
  Scenario: A summary by an App that is not this project's agent App is ignored
    Given PR 12 has a "review" summary "blocking=2 nonblocking=0" by "claude[bot]"
    And PR 12 has a run record "role=engineer step=implement round=1 outcome=ok turns=5" by "claude[bot]"
    When the metrics run
    Then row 12 has review_runs "0", ai_runs "0"

  @AC32
  Scenario: Without the agent App's slug the run stops, since its records cannot be trusted
    Given an existing metrics file
    And VIDHI_AGENT_SLUG is not set
    When the metrics command runs
    Then it exits with code 2 and says "VIDHI_AGENT_SLUG"
    And the metrics file is unchanged

  @AC32
  Scenario: A run record quoted inside other text is not counted
    Given "acme-team[bot]" commented "Ledger reply: <!-- harness-run v1 project=example role=engineer step=implement round=1 outcome=ok turns=99 -->" on PR 12
    When the metrics run
    Then row 12 has ai_runs "0", turns_eng "0"

  @AC32
  Scenario: C94 One failed check on the first commit means CI did not pass first time
    Given the first commit of PR 12 has checks "success, failure"
    When the metrics run
    Then row 12 has ci_first_pass "false"

  # Edge

  @AC32
  Scenario: C95 Open and closed PRs have no lead time
    Given PR 12
    And PR 13 was closed without merging
    When the metrics run
    Then row 12 has state "open", lead_time_hours ""
    And row 13 has state "closed", lead_time_hours ""

  @AC32
  Scenario: C96 A PR with no owner label has an empty owner
    Given PR 12
    When the metrics run
    Then row 12 has owner "", human_catch "false"

  @AC33
  Scenario: C97 A PR with both owner labels stops the run
    Given an existing metrics file
    And PR 12 labelled "owner:ai"
    And PR 12 labelled "owner:human"
    When the metrics run
    Then it exits with code 1 and says "PR 12"
    And the metrics file is unchanged

  @AC32
  Scenario: C98 Pull requests are read across pages
    Given GitHub has 130 pull requests
    When the metrics run against GitHub
    Then the file has 130 rows

  @AC32
  Scenario: C98 No pull requests give only the header row
    Given GitHub has 0 pull requests
    When the metrics run against GitHub
    Then the file has 0 rows

  @AC32
  Scenario: C99 No checks on the first commit leave ci_first_pass empty
    Given PR 12
    When the metrics run
    Then row 12 has ci_first_pass ""

  @AC32
  Scenario: C100 A title with commas and quotes reads back unchanged
    Given PR 12 titled 'Fix "login", again'
    When the metrics run
    Then row 12 has title 'Fix "login", again'

  @AC32
  Scenario: A title that looks like a spreadsheet formula is stored as plain text
    Given PR 12 titled '=HYPERLINK("http://x")'
    When the metrics run
    Then row 12 has title ''=HYPERLINK("http://x")'
