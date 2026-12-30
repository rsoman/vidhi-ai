"""The AC coverage check: every criterion has a tagged scenario (spec 007 AC1 to AC11, plan 007).

Each test builds a real git repository in a temp folder with the example project settings (tests
live under backend/tests/), commits a base, then commits a spec and scenarios on top, the way a
PR would. GitHub is the in-memory FakeGitHub, so no network is needed.
"""

import json
from pathlib import Path

import pytest

from tests.conftest import git
from tests.fakes import BOT, FakeGitHub, approve_plan
from vidhi.cli import ac_coverage as cli
from vidhi.core.ac_coverage import CoverageResult
from vidhi.core.context import PrContext
from vidhi.core.project import Project, load_project
from vidhi.core.team_message import without_state
from vidhi.services import ac_coverage
from vidhi.services.run_step import ClaudeRun, run_step

TRUSTED = frozenset({BOT, "the-owner"})
APPROVERS = frozenset({"the-owner"})
SPEC = "specs/007-demo.md"
FEATURES = "backend/tests/features"
# A spec with three criteria; AC2's text runs over two lines.
SPEC_TEXT = """# 007: Demo

- **Status:** approved

## Goal

AC9 is mentioned here, outside the criteria, and is not one.

## Acceptance criteria

- **AC1** A learner sees their streak.
- **AC2** A learner with no lessons sees an empty
  streak and a hint.
- **AC3** A learner can reset the streak.

## Decisions

- **AC4** Not a criterion: it sits under another heading.
"""
# Scenarios of spec 007 covering AC1 to AC3, two of them for AC1.
COVERING = """@spec-007
Feature: Streaks

  @AC1
  Scenario: The streak is shown
    Given a learner
    Then the streak is shown

  @AC1 @AC2
  Scenario: An empty streak
    Given a learner with no lessons
    Then the streak is empty

  @AC3
  Scenario: Reset
    When the learner resets
    Then the streak is 0
"""
# The sentence every result ends with (AC11).
HONEST = "the test review judges whether each scenario really tests it"


def _write(repo: Path, path: str, body: str) -> None:
    """Write one file under repo, creating its folders."""
    target = repo / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(body, encoding="utf-8")


def _commit(repo: Path, message: str) -> str:
    """Commit everything with this message and return the new commit's id."""
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", message)
    return git(repo, "rev-parse", "HEAD")


@pytest.fixture
def repo(git_repo: Path) -> Path:
    """The example project with one commit, the PR's base."""
    _commit(git_repo, "base")
    return git_repo


@pytest.fixture
def base(repo: Path) -> str:
    """The base commit."""
    return git(repo, "rev-parse", "HEAD")


@pytest.fixture
def project(repo: Path) -> Project:
    """The example project's settings."""
    return load_project(repo)


def _pr(repo: Path, spec: str = SPEC_TEXT, scenarios: str = COVERING) -> None:
    """Commit the PR's spec, then its scenarios (a `Scenarios:` commit, as the tests step does)."""
    _write(repo, SPEC, spec)
    _commit(repo, "Spec 007")
    _write(repo, f"{FEATURES}/streak.feature", scenarios)
    _commit(repo, "Scenarios: spec 007")


def _check(repo: Path, project: Project, base: str) -> CoverageResult:
    """The check for the PR from base to HEAD, as harness-step runs it."""
    return ac_coverage.check_pr_files(repo, project, base=base, head="HEAD")


# AC1: after a test step, before the red check.


class FakeClaude:
    """Stands in for Claude: a run that succeeds at once, without touching the files."""

    def __call__(self, command: list[str], env: dict[str, str]) -> str:
        """Return a successful result message."""
        return json.dumps({"type": "result", "subtype": "success", "num_turns": 3})


def _tests_step(repo: Path, base: str) -> tuple[int, FakeGitHub]:
    """Run `harness-step tests 7` in repo with the owner's approval; the exit code and the PR."""
    github = FakeGitHub(head_sha=git(repo, "rev-parse", "HEAD"))
    github.base_sha = base
    github.post_as("the-owner", "/approve-spec")
    approve_plan(github)
    outcome = run_step(
        "tests",
        7,
        PrContext(load_project(repo), github, APPROVERS, TRUSTED),
        ClaudeRun(FakeClaude(), repo=repo),
    )
    return outcome.code, github


@pytest.mark.spec007_AC1
def test_tests_step_checks_coverage_before_the_red_check(repo: Path, base: str) -> None:
    """A covered spec with a test that already passes: coverage is posted, then the red check
    fails, in that order."""
    _pr(repo)
    _write(repo, "backend/tests/test_streak.py", "def test_it():\n    assert True\n")
    _commit(repo, "Red: spec 007")
    code, github = _tests_step(repo, base)
    bodies = [without_state(c.body) for c in github.stored]
    coverage = [i for i, b in enumerate(bodies) if b.startswith("AC coverage for spec 007")]
    red = [i for i, b in enumerate(bodies) if b.startswith("Red check failed")]
    assert code == 1
    assert coverage and red, bodies
    assert coverage[0] < red[0]
    # The run is recorded as failed, so nothing treats the tests as written.
    record = next(body for body in bodies if body.startswith("Run record"))
    assert "outcome=error" in record


@pytest.mark.spec007_AC1
@pytest.mark.spec007_AC2
def test_tests_step_fails_on_a_missing_criterion_without_running_the_red_check(
    repo: Path, base: str
) -> None:
    """AC3 has no scenario: the step fails, names it, and the red check does not run."""
    _pr(repo, scenarios=COVERING.replace("@AC3\n", ""))
    _write(repo, "backend/tests/test_streak.py", "def test_it():\n    assert True\n")
    _commit(repo, "Red: spec 007")
    code, github = _tests_step(repo, base)
    bodies = "\n".join(c.body for c in github.stored)
    assert code == 1
    assert "AC3" in bodies and "A learner can reset the streak." in bodies
    assert "Red check failed" not in bodies


# AC2: an uncovered criterion is named with its text.


@pytest.mark.spec007_AC2
def test_uncovered_criterion_is_named_with_its_whole_text(
    repo: Path, project: Project, base: str
) -> None:
    """AC2 has no scenario; its text, over two lines in the spec, is shown on one line."""
    _pr(repo, scenarios=COVERING.replace("@AC1 @AC2", "@AC1"))
    result = _check(repo, project, base)
    assert result.passed is False
    assert "AC2: A learner with no lessons sees an empty streak and a hint." in result.message
    assert "AC1:" not in result.message


# AC3: a tag the spec does not have is named with where it is.


@pytest.mark.spec007_AC3
def test_unknown_tag_is_named_with_file_line_scenario_and_tag(
    repo: Path, project: Project, base: str
) -> None:
    """@AC9 on the reset scenario: the file, the line of the scenario, its name and the tag."""
    _pr(repo, scenarios=COVERING.replace("@AC3\n", "@AC3 @AC9\n"))
    result = _check(repo, project, base)
    assert result.passed is False
    assert f"{FEATURES}/streak.feature:15" in result.message
    assert '"Reset"' in result.message and "@AC9" in result.message


@pytest.mark.spec007_AC3
@pytest.mark.parametrize("typo", ["@ac3", "@AC3a", "@Ac3"])
def test_misspelt_criterion_tag_is_named(
    repo: Path, project: Project, base: str, typo: str
) -> None:
    """A tag that looks like a criterion tag but is not one is a wrong tag, never skipped."""
    _pr(repo, scenarios=COVERING.replace("  @AC3\n", f"  @AC3 {typo}\n"))
    result = _check(repo, project, base)
    assert result.passed is False
    assert typo in result.message


# AC4: the coverage list when everything is covered.


@pytest.mark.spec007_AC4
def test_complete_coverage_lists_each_criterion_with_its_scenario_count(
    repo: Path, project: Project, base: str
) -> None:
    """AC1 has two scenarios, AC2 and AC3 one each."""
    _pr(repo)
    result = _check(repo, project, base)
    assert result.passed is True
    assert result.message.startswith(f"AC coverage for spec 007 ({SPEC})")
    for row in ("| AC1 | 2 |", "| AC2 | 1 |", "| AC3 | 1 |"):
        assert row in result.message


@pytest.mark.spec007_AC4
def test_tests_step_posts_the_coverage_list_on_the_pr(repo: Path, base: str) -> None:
    """A tests step leaves the coverage list on the PR, whatever the red check says after it."""
    _pr(repo)
    _, github = _tests_step(repo, base)
    assert any("| AC1 | 2 |" in c.body for c in github.stored)


@pytest.mark.spec007_AC4
def test_scenario_outline_counts_once(repo: Path, project: Project, base: str) -> None:
    """An outline is one scenario however many example rows it has; tags on its Examples count."""
    outline = COVERING + (
        "\n  Scenario Outline: Streak lengths\n    Given <n> lessons\n\n"
        "    @AC3\n    Examples:\n      | n |\n      | 1 |\n      | 2 |\n"
    )
    _pr(repo, scenarios=outline)
    result = _check(repo, project, base)
    assert "| AC3 | 2 |" in result.message


# AC5: the project's checks, on every push to the PR.


def _ci(repo: Path, project: Project, base: str, github: FakeGitHub) -> CoverageResult:
    """The CI check for PR 7, as test-guard.yml runs it."""
    github.head_sha = git(repo, "rev-parse", "HEAD")
    context = PrContext(project, github, APPROVERS, TRUSTED)
    return ac_coverage.check_pr(repo, context, pr=7, base=base)


@pytest.mark.spec007_AC5
def test_ci_fails_when_a_scenario_is_retagged_after_review(
    repo: Path, project: Project, base: str
) -> None:
    """A later push retags the reset scenario: CI fails, naming the criterion left uncovered."""
    _pr(repo)
    _write(repo, f"{FEATURES}/streak.feature", COVERING.replace("@AC3\n", "@AC1\n"))
    _commit(repo, "Implement AC1")
    result = _ci(repo, project, base, FakeGitHub())
    assert result.passed is False
    assert "AC3: A learner can reset the streak." in result.message


@pytest.mark.spec007_AC5
def test_ci_fails_when_a_scenario_is_deleted(repo: Path, project: Project, base: str) -> None:
    """The feature file is deleted: every criterion is uncovered."""
    _pr(repo)
    git(repo, "rm", "-q", f"{FEATURES}/streak.feature")
    _commit(repo, "Implement")
    result = _ci(repo, project, base, FakeGitHub())
    assert result.passed is False
    assert "AC1:" in result.message and "AC3:" in result.message


@pytest.mark.spec007_AC5
def test_ci_waits_until_the_tests_step_has_run(repo: Path, project: Project, base: str) -> None:
    """A spec under review, with no scenarios yet, is not failed by CI."""
    _write(repo, SPEC, SPEC_TEXT)
    _commit(repo, "Spec 007")
    result = _ci(repo, project, base, FakeGitHub())
    assert result.passed is True
    assert "not checked yet" in result.message


@pytest.mark.spec007_AC5
def test_ci_checks_once_a_trusted_tests_run_record_is_on_the_pr(
    repo: Path, project: Project, base: str
) -> None:
    """No `Scenarios:` commit, but harness-step's tests run record: the PR is checked."""
    _write(repo, SPEC, SPEC_TEXT)
    _commit(repo, "Spec 007")
    github = FakeGitHub()
    github.create_comment(
        7,
        "Run record: tests.\n<!-- harness-run v1 project=example role=engineer step=tests "
        "round=1 outcome=ok -->",
    )
    result = _ci(repo, project, base, github)
    assert result.passed is False
    assert "AC1:" in result.message


@pytest.mark.spec007_AC5
def test_ci_ignores_a_tests_run_record_from_an_untrusted_account(
    repo: Path, project: Project, base: str
) -> None:
    """A run record anyone could post does not make CI check (or skip) anything."""
    _write(repo, SPEC, SPEC_TEXT)
    _commit(repo, "Spec 007")
    github = FakeGitHub()
    github.post_as(
        "mallory",
        "<!-- harness-run v1 project=example role=engineer step=tests round=1 outcome=ok -->",
    )
    assert _ci(repo, project, base, github).passed is True


@pytest.mark.spec007_AC5
def test_ci_command_exits_1_on_a_gap_and_prints_the_result(
    repo: Path,
    base: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """harness-ac-coverage --pr N --base SHA: exit 1, and the result printed."""
    _pr(repo, scenarios=COVERING.replace("@AC3\n", ""))
    github = FakeGitHub(head_sha=git(repo, "rev-parse", "HEAD"))
    monkeypatch.chdir(repo)
    monkeypatch.setenv("HARNESS_OWNER", "the-owner")
    monkeypatch.setattr(cli, "client_for", lambda project: github)
    monkeypatch.setattr("sys.argv", ["harness-ac-coverage", "--pr", "7", "--base", base])
    with pytest.raises(SystemExit) as exit_info:
        cli.main()
    assert exit_info.value.code == 1
    assert "AC3" in capsys.readouterr().out


@pytest.mark.spec007_AC5
def test_command_by_hand_checks_one_spec(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """harness-ac-coverage --spec PATH: exit 0 and the coverage list when covered."""
    _pr(repo)
    monkeypatch.chdir(repo)
    monkeypatch.setattr("sys.argv", ["harness-ac-coverage", "--spec", SPEC])
    with pytest.raises(SystemExit) as exit_info:
        cli.main()
    assert exit_info.value.code == 0
    assert "| AC1 | 2 |" in capsys.readouterr().out


@pytest.mark.spec007_AC5
def test_test_guard_workflow_runs_the_coverage_check() -> None:
    """The reusable workflow runs the command on every push, even after an earlier step failed."""
    workflow = (Path(__file__).parents[1] / ".github/workflows/test-guard.yml").read_text(
        encoding="utf-8"
    )
    assert "- name: AC coverage" in workflow
    step = workflow.split("- name: AC coverage", 1)[1]
    assert "if: ${{ !cancelled() }}" in step
    assert 'harness-ac-coverage --pr "$PR_NUMBER" --base "$BASE_SHA"' in step


# AC6: no spec, an unknown spec, a spec with no criteria.


@pytest.mark.spec007_AC6
def test_pr_with_no_spec_fails_saying_where_it_looked(
    repo: Path, project: Project, base: str
) -> None:
    """Scenarios but no spec file in the PR."""
    _write(repo, f"{FEATURES}/streak.feature", COVERING)
    _commit(repo, "Scenarios: spec 007")
    result = _check(repo, project, base)
    assert result.passed is False
    assert "no spec" in result.message and "specs/" in result.message


@pytest.mark.spec007_AC6
def test_pr_with_two_new_specs_fails_naming_both(repo: Path, project: Project, base: str) -> None:
    """Two added specs: the check cannot tell which one the PR delivers."""
    _write(repo, "specs/008-other.md", SPEC_TEXT)
    _pr(repo)
    result = _check(repo, project, base)
    assert result.passed is False
    assert SPEC in result.message and "specs/008-other.md" in result.message


@pytest.mark.spec007_AC6
def test_an_added_spec_wins_over_a_changed_one(repo: Path, project: Project, base: str) -> None:
    """The PR adds spec 007 and fixes the status line of an older spec: spec 007 is checked."""
    _write(repo, "specs/003-old.md", "# 003\n\n- **Status:** draft\n")
    base = _commit(repo, "old spec")
    _write(repo, "specs/003-old.md", "# 003\n\n- **Status:** approved\n")
    _pr(repo)
    result = _check(repo, project, base)
    assert result.passed is True, result.message
    assert "spec 007" in result.message


@pytest.mark.spec007_AC6
def test_the_template_is_not_a_spec(repo: Path, project: Project, base: str) -> None:
    """Changing specs/_template.md does not make a PR deliver a spec."""
    _write(repo, "specs/_template.md", SPEC_TEXT)
    _commit(repo, "template")
    result = _check(repo, project, base)
    assert result.passed is False
    assert "no spec" in result.message


@pytest.mark.spec007_AC6
def test_a_named_spec_that_does_not_exist_fails_naming_it(repo: Path, project: Project) -> None:
    """By hand, --spec names a file that is not there."""
    result = ac_coverage.check_spec(repo, project, "specs/099-missing.md")
    assert result.passed is False
    assert "specs/099-missing.md" in result.message


@pytest.mark.spec007_AC6
def test_spec_with_no_criteria_fails(repo: Path, project: Project, base: str) -> None:
    """A spec whose criteria section is empty fails, naming the spec."""
    _pr(repo, spec="# 007: Demo\n\n## Acceptance criteria\n\nNone yet.\n")
    result = _check(repo, project, base)
    assert result.passed is False
    assert SPEC in result.message and "no criteria" in result.message


@pytest.mark.spec007_AC6
def test_spec_with_a_criterion_twice_fails_naming_it(
    repo: Path, project: Project, base: str
) -> None:
    """Two bullets both called AC2: the spec is ambiguous."""
    _pr(repo, spec=SPEC_TEXT.replace("- **AC3**", "- **AC2**"))
    result = _check(repo, project, base)
    assert result.passed is False
    assert "AC2" in result.message and "twice" in result.message


# AC7: only tags on scenarios count.


@pytest.mark.spec007_AC7
@pytest.mark.parametrize(
    "prose",
    [
        "  # @AC3 covered by the reset scenario\n",
        "  Scenario: Reset covers @AC3\n    When the learner resets\n",
        '  Scenario: Reset\n    When the learner resets\n      """\n      @AC3\n      """\n',
    ],
    ids=["comment", "scenario name", "doc string"],
)
def test_criterion_in_prose_does_not_count(
    repo: Path, project: Project, base: str, prose: str
) -> None:
    """AC3's only mention is in a comment, a name or a doc string: still uncovered."""
    head = COVERING.split("  @AC3\n")[0]
    # An untagged scenario after the prose, which a tag read from the prose would land on.
    _pr(repo, scenarios=head + prose + "\n  Scenario: After\n    Given y\n")
    result = _check(repo, project, base)
    assert result.passed is False
    assert "AC3: A learner can reset the streak." in result.message


@pytest.mark.spec007_AC7
def test_criterion_tag_on_the_feature_line_does_not_count(
    repo: Path, project: Project, base: str
) -> None:
    """@AC3 on the Feature line would claim every scenario in the file covers it."""
    scenarios = COVERING.replace("@spec-007\n", "@spec-007 @AC3\n").replace("  @AC3\n", "")
    _pr(repo, scenarios=scenarios)
    result = _check(repo, project, base)
    assert result.passed is False
    assert "AC3: A learner can reset the streak." in result.message


@pytest.mark.spec007_AC7
def test_feature_files_outside_the_test_paths_do_not_count(
    repo: Path, project: Project, base: str
) -> None:
    """A feature file under docs/ is not one of the project's scenarios."""
    _write(repo, SPEC, SPEC_TEXT)
    _write(repo, "docs/streak.feature", COVERING)
    _commit(repo, "Scenarios: spec 007")
    result = _check(repo, project, base)
    assert result.passed is False
    assert "AC1:" in result.message


@pytest.mark.spec007_AC7
def test_untracked_feature_files_do_not_count(repo: Path, project: Project, base: str) -> None:
    """A feature file never committed is not on the PR."""
    _write(repo, SPEC, SPEC_TEXT)
    _commit(repo, "Spec 007")
    _write(repo, f"{FEATURES}/streak.feature", COVERING)
    result = _check(repo, project, base)
    assert result.passed is False


# AC8: only the delivered spec's scenarios count.


OTHER_SPEC = """@spec-005
Feature: Another spec's scenarios

  @AC1 @AC2 @AC3 @AC40
  Scenario: Something else
    Given anything
"""


@pytest.mark.spec007_AC8
def test_another_specs_tags_neither_cover_nor_break(
    repo: Path, project: Project, base: str
) -> None:
    """Spec 005's scenarios tag AC1 to AC3 and AC40; spec 007 still misses AC3 and nothing else."""
    _write(repo, f"{FEATURES}/other.feature", OTHER_SPEC)
    _commit(repo, "spec 005 scenarios")
    _pr(repo, scenarios=COVERING.replace("@AC3\n", ""))
    result = _check(repo, project, base)
    assert result.passed is False
    assert "AC3: A learner can reset the streak." in result.message
    assert "@AC40" not in result.message


@pytest.mark.spec007_AC8
def test_scenarios_without_a_spec_tag_count_for_no_spec(
    repo: Path, project: Project, base: str
) -> None:
    """Without @spec-007 the scenarios belong to no spec, and the message says how to tag them."""
    _pr(repo, scenarios=COVERING.replace("@spec-007\n", ""))
    result = _check(repo, project, base)
    assert result.passed is False
    assert "@spec-007" in result.message


@pytest.mark.spec007_AC8
def test_spec_tag_on_a_scenario_or_rule_works_too(repo: Path, project: Project, base: str) -> None:
    """The spec tag may sit on a Rule or on the scenario itself; the number is read as a number."""
    scenarios = (
        "Feature: Mixed\n\n  @spec-007 @AC3\n  Scenario: Ours\n    Given z\n\n"
        "  @spec-005 @AC3\n  Scenario: Not ours\n    Given y\n\n"
        "  @spec-7\n  Rule: Streaks\n\n    @AC1 @AC2\n    Scenario: One\n      Given x\n"
    )
    _pr(repo, scenarios=scenarios)
    result = _check(repo, project, base)
    assert result.passed is True, result.message
    assert "| AC3 | 1 |" in result.message


# AC9: criteria marked as not testable by a scenario.


EXCLUDED = SPEC_TEXT.replace(
    "- **AC3** A learner can reset the streak.",
    "- **AC3** The guide explains streaks. *Not testable by a scenario:* checked by the review\n"
    "  of the guide.",
)


@pytest.mark.spec007_AC9
def test_excluded_criterion_is_listed_with_its_reason(
    repo: Path, project: Project, base: str
) -> None:
    """AC3 has no scenario but is marked, with a reason: listed as excluded, not failed."""
    _pr(repo, spec=EXCLUDED, scenarios=COVERING.replace("@AC3\n", ""))
    result = _check(repo, project, base)
    assert result.passed is True, result.message
    assert "| AC3 | excluded: checked by the review of the guide. |" in result.message


@pytest.mark.spec007_AC9
def test_exclusion_without_a_reason_does_not_count(repo: Path, project: Project, base: str) -> None:
    """A mark with no reason leaves the criterion needing a scenario."""
    spec = SPEC_TEXT.replace("reset the streak.", "reset the streak. Not testable by a scenario:")
    _pr(repo, spec=spec, scenarios=COVERING.replace("@AC3\n", ""))
    result = _check(repo, project, base)
    assert result.passed is False
    assert "AC3:" in result.message


@pytest.mark.spec007_AC9
def test_tag_for_an_excluded_criterion_is_not_a_wrong_tag(
    repo: Path, project: Project, base: str
) -> None:
    """A scenario tagged with an excluded criterion is fine."""
    _pr(repo, spec=EXCLUDED)
    assert _check(repo, project, base).passed is True


# AC10: the check only reads.


def _snapshot(repo: Path) -> dict[str, bytes]:
    """Every file under repo, git's own folder included, by path, with its bytes."""
    return {str(p.relative_to(repo)): p.read_bytes() for p in repo.rglob("*") if p.is_file()}


@pytest.mark.spec007_AC10
@pytest.mark.parametrize("scenarios", [COVERING, COVERING.replace("@AC3\n", "@AC9\n")])
def test_check_changes_no_file(repo: Path, project: Project, base: str, scenarios: str) -> None:
    """Passing or failing, the working tree, the index and git's files are byte for byte the
    same."""
    _pr(repo, scenarios=scenarios)
    status = git(repo, "status", "--porcelain")
    before = _snapshot(repo)
    _check(repo, project, base)
    _ci(repo, project, base, FakeGitHub())
    assert _snapshot(repo) == before
    assert git(repo, "status", "--porcelain") == status


# AC11: a pass is never shown as the criteria being tested.


@pytest.mark.spec007_AC11
@pytest.mark.parametrize("scenarios", [COVERING, COVERING.replace("@AC3\n", "")])
def test_message_says_what_the_check_proves(
    repo: Path, project: Project, base: str, scenarios: str
) -> None:
    """Pass or fail, the message says it proves a tag exists and the test review judges the
    rest; it never says the criteria are tested."""
    _pr(repo, scenarios=scenarios)
    message = _check(repo, project, base).message
    assert "tagged" in message and HONEST in message
    assert "criteria are tested" not in message.lower()
    assert "fully tested" not in message.lower()
