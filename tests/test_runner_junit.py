"""A runner can say how to write a JUnit report (spec 002 AC10, port 6 row 4).

The red check reads each new test's result from a JUnit XML report, so a project's [[runners]]
entry gains an optional `junit` list: the extra arguments that make its command write one, with
`{junit}` standing for the report's path.
"""

from pathlib import Path

import pytest

from tests.conftest import write_settings
from vidhi.core.project import ProjectConfigError, Runner, load_project

PYTEST_RUNNER = """
[[runners]]
prefix = "tests/"
cwd = "."
command = ["pytest", "{path}"]
junit = ["--junitxml", "{junit}"]
"""


@pytest.mark.AC10
def test_a_runner_reads_its_junit_arguments(tmp_path: Path) -> None:
    """The junit list is kept as a tuple, in order."""
    write_settings(tmp_path, extra=PYTEST_RUNNER)
    runner = load_project(tmp_path).runners[-1]
    assert runner == Runner("tests/", ".", ("pytest", "{path}"), ("--junitxml", "{junit}"))


@pytest.mark.AC10
def test_a_runner_without_junit_has_none(example_repo: Path) -> None:
    """Old settings without junit still load; the red check then reports the runner."""
    assert load_project(example_repo).runners[0].junit == ()


@pytest.mark.AC10
def test_junit_arguments_must_name_the_report(tmp_path: Path) -> None:
    """A junit list without {junit} could never tell the harness where the report is."""
    write_settings(tmp_path, extra=PYTEST_RUNNER.replace('"{junit}"', '"report.xml"'))
    with pytest.raises(ProjectConfigError, match=r"\{junit\}"):
        load_project(tmp_path)
