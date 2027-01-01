"""Any test tool can be used by naming it in the settings."""

import io
import json
import sys
import tomllib
from contextlib import nullcontext
from dataclasses import replace
from pathlib import Path
from typing import TextIO

import pytest

from tests.conftest import git
from vidhi.adapters import docker
from vidhi.core.fix_proof import after_problem, failed_before
from vidhi.core.project import Project, ProjectConfigError, load_project, parse_project
from vidhi.core.runners import Runner, read_runners
from vidhi.core.test_files import kind_for
from vidhi.core.test_runs import FileRun
from vidhi.core.test_verdict import Case, read_cases, unexpected
from vidhi.services.container_runs import ContainerRuns
from vidhi.services.doctor import check_project
from vidhi.services.fix_loop import check_regression
from vidhi.services.red_check import RedResult, red_check
from vidhi.services.setup_files import Answers, plan_files, template_dir
from vidhi.services.setup_images import ImageSetup, check_image_answers
from vidhi.services.test_settings import settings_for_tests

# A stand-in test tool: the "test file" holds the report the tool writes. It writes no report for
# a file that says NO REPORT, and fails when the report holds a failure.
TOOL = """
import os, pathlib, sys
text = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
out = os.environ.get("REPORT_AT") or sys.argv[2]
if "NO REPORT" not in text:
    pathlib.Path(out).write_text(text, encoding="utf-8")
sys.exit(1 if "<failure" in text or "<error" in text or "NO REPORT" in text else 0)
"""


def _kind(prefix: str = "tests/", extra: str = "") -> str:
    """One kind of test run by the stand-in tool."""
    command = json.dumps([sys.executable, "-c", TOOL, "{path}"])
    junit = "" if "REPORT_AT" in extra else 'junit = ["{junit}"]\n'
    return f'\n[[runners]]\nprefix = "{prefix}"\ncwd = "."\ncommand = {command}\n{junit}{extra}'


BROWSER = """files = ["*.spec.ts"]
name = "browser tests"
expected_types = ["expect.", "AssertionError"]
expected_messages = ["expect("]
"""


def _report(*outcomes: str) -> str:
    """A JUnit report with one test for each outcome given as the element inside the test."""
    cases = "".join(f'<testcase name="t{i}">{inner}</testcase>' for i, inner in enumerate(outcomes))
    return f"<testsuite>{cases}</testsuite>"


def _failure(kind: str = "", message: str = "", tag: str = "failure") -> str:
    """A failed test, as a report writes it."""
    return f'<{tag} type="{kind}" message="{message}">trace</{tag}>'


ASSERT = _failure(message="assert 1 == 2")
MISSING = _failure(message="ModuleNotFoundError: No module named 'app'")


def _project(repo: Path, kinds: str) -> Project:
    """The example project with these kinds of test, committed."""
    settings = repo / ".harness" / "project.toml"
    text = settings.read_text(encoding="utf-8").split("\n[[runners]]")[0]
    settings.write_text(text + kinds, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "settings")
    return load_project(repo)


def _add(repo: Path, files: dict[str, str]) -> str:
    """Commit these files and return the commit before them."""
    base = git(repo, "rev-parse", "HEAD").strip()
    for path, text in files.items():
        (repo / path).parent.mkdir(parents=True, exist_ok=True)
        (repo / path).write_text(text, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "work")
    return base


def _red(repo: Path, kinds: str, files: dict[str, str]) -> RedResult:
    """The check of new tests, for a project with these kinds that adds these files."""
    project = _project(repo, kinds)
    base = _add(repo, files)
    return red_check(repo, project, base=base)


@pytest.mark.spec064_AC1
def test_a_new_kind_of_test_is_found_by_its_file_names(git_repo: Path) -> None:
    result = _red(git_repo, _kind("e2e/", BROWSER), {"e2e/login.spec.ts": _report(ASSERT)})

    assert not result.passed
    assert "e2e/login.spec.ts::t0: not an expected failure" in result.problems[0]


@pytest.mark.spec064_AC2
@pytest.mark.parametrize("name", ["test_a.py", "a.test.ts", "a.test.tsx"])
@pytest.mark.parametrize(
    "inner",
    [
        ASSERT,
        _failure(message="expected 1 to be 2"),
        _failure("AssertionError", "boom"),
        _failure(message="NotImplementedError: later"),
    ],
)
def test_a_kind_that_says_nothing_judges_as_before(git_repo: Path, name: str, inner: str) -> None:
    result = _red(git_repo, _kind(), {f"tests/{name}": _report(inner)})

    assert result.passed, result.problems


@pytest.mark.spec064_AC3
def test_a_test_outside_every_folder_fails_and_is_named(git_repo: Path) -> None:
    result = _red(git_repo, _kind(), {"tests/test_a.py": _report(ASSERT), "lib/test_extra.py": "x"})

    assert result.problems == ("lib/test_extra.py is in no test folder of the project settings.",)


@pytest.mark.spec064_AC3
def test_a_change_with_no_new_test_says_what_was_looked_for(git_repo: Path) -> None:
    result = _red(git_repo, _kind(), {"login.check.ts": "x"})

    assert result.problems == (
        "No new tests were found. Looked for test_*.py, *.test.ts, *.test.tsx in tests/.",
    )


@pytest.mark.spec064_AC4
def test_fixed_values_reach_the_test_and_can_hold_the_report_place(git_repo: Path) -> None:
    kinds = _kind(extra='env = { REPORT_AT = "{junit}" }\n')

    result = _red(git_repo, kinds, {"tests/test_a.py": _report(ASSERT)})

    assert result.passed, result.problems


@pytest.mark.spec064_AC4
@pytest.mark.parametrize(
    "name",
    [
        "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN", "GH_TOKEN",
        "GITHUB_TOKEN", "VIDHI_AGENT_TOKEN", "VIDHI_AGENT_KEY", "PATH", "HOME", "USERPROFILE",
        "Path", "github_token",
    ],
)  # fmt: skip
def test_a_sign_in_or_a_system_name_is_refused(git_repo: Path, name: str) -> None:
    with pytest.raises(ProjectConfigError) as raised:
        _project(git_repo, _kind(extra=f'env = {{ {name} = "x" }}\n'))

    assert str(raised.value) == (
        f'The test setting "{name}" is not allowed: a test is never given a sign-in. '
        "Remove it from the project settings."
    )


@pytest.mark.spec064_AC4
@pytest.mark.parametrize("env", ['env = { "A=B" = "x" }', "env = { A = 1 }", 'env = "A=B"'])
def test_values_that_are_not_names_and_text_are_refused(git_repo: Path, env: str) -> None:
    with pytest.raises(ProjectConfigError):
        _project(git_repo, _kind(extra=env + "\n"))


@pytest.mark.spec064_AC5
def test_an_unexpected_failure_says_what_was_reported_and_looked_for(git_repo: Path) -> None:
    result = _red(git_repo, _kind(), {"tests/test_login.py": _report(MISSING)})

    assert result.problems == (
        "tests/test_login.py::t0: not an expected failure (ModuleNotFoundError). Expected: "
        'AssertionError, NotImplementedError, or a message starting "assert " or "expected ".',
    )


@pytest.mark.spec064_AC5
@pytest.mark.parametrize(
    ("inner", "said"),
    [("", "already passes"), ("<skipped/>", "skipped; a new test must run and fail")],
)
def test_a_new_test_that_passes_or_is_skipped_fails(git_repo: Path, inner: str, said: str) -> None:
    result = _red(git_repo, _kind(), {"tests/test_a.py": _report(inner)})

    assert said in result.problems[0]


@pytest.mark.spec064_AC6
@pytest.mark.parametrize(
    ("allowed", "inner", "expected"),
    [
        ("true", _failure("AssertionError", "1 != 2", "error"), True),
        ("false", _failure("AssertionError", "1 != 2", "error"), False),
        ("true", _failure("TypeError", "x is not a function", "error"), False),
        ("true", _failure("expect.toBe", "", "failure"), True),
        ("true", _failure("FAILURE", "Expect(received)", "failure"), True),
        ("true", _failure("FAILURE", "Test timeout", "failure"), False),
    ],
)
def test_an_error_is_expected_only_when_the_kind_says_so(
    git_repo: Path, allowed: str, inner: str, expected: bool
) -> None:
    kinds = _kind("e2e/", BROWSER + f"errors_expected = {allowed}\n")

    result = _red(git_repo, kinds, {"e2e/a.spec.ts": _report(inner)})

    assert result.passed is expected, result.problems


@pytest.mark.spec064_AC7
@pytest.mark.parametrize("report", ["<testsuite/>", "<testsuites/>"])
def test_a_report_with_no_test_never_passes(git_repo: Path, report: str) -> None:
    result = _red(git_repo, _kind(), {"tests/test_a.py": report})

    assert result.problems == ("tests/test_a.py: the tool ran no test in this file.",)


@pytest.mark.spec064_AC8
@pytest.mark.parametrize("report", ["NO REPORT", "not xml"])
def test_no_report_that_can_be_read_names_the_kind_and_the_setting(
    git_repo: Path, report: str
) -> None:
    result = _red(git_repo, _kind("e2e/", BROWSER), {"e2e/a.spec.ts": report})

    assert result.problems == (
        "No report for e2e/a.spec.ts (browser tests). Check the report setting of this kind of "
        "test.",
    )


@pytest.mark.spec064_AC10
@pytest.mark.parametrize(
    ("line", "what"),
    [
        ("files = []", "file names"),
        ("expected_types = []", "expected failure types"),
        ("expected_messages = []", "expected failure messages"),
    ],
)
@pytest.mark.parametrize(("name", "label"), [('name = "browser tests"\n', "browser tests"),
                                            ("", "tests in tests/")])  # fmt: skip
def test_the_health_check_fails_an_empty_list(
    git_repo: Path, line: str, what: str, name: str, label: str
) -> None:
    _project(git_repo, _kind(extra=name + line + "\n"))
    settings = git_repo / ".harness" / "project.toml"
    text = settings.read_text(encoding="utf-8")
    if "vidhi_version" not in text:
        text = text.replace("[project]", '[project]\nvidhi_version = "0.2.0"')
        settings.write_text(text, encoding="utf-8")

    version = load_project(git_repo).vidhi_version
    problems = check_project(git_repo, generic_dir=None, running_version=version)

    said = f"The {label} have an empty list of {what}. Name at least one, or remove the line."
    assert said in problems


FIXABLE = """
import pathlib, sys
text = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
before, after = text.split("|")
chosen = after if pathlib.Path("fix.txt").exists() else before
if chosen != "NO REPORT":
    pathlib.Path(sys.argv[2]).write_text(chosen, encoding="utf-8")
sys.exit(1 if "<failure" in chosen or "<error" in chosen or chosen == "NO REPORT" else 0)
"""


@pytest.mark.spec064_AC11
@pytest.mark.parametrize(
    ("before", "after", "passed", "said"),
    [
        (_report(ASSERT, ""), _report("", ""), True, "passes after it"),
        (_report(MISSING), _report(""), False, "failed before the fix, but not in an expected way"),
        (_report(ASSERT, MISSING), _report(""), False, "but not in an expected way"),
        (_report(_failure(message="x", tag="error")), _report(""), False, "not in an expected way"),
        (_report(""), _report(""), False, "passed before the fix, so it proves nothing"),
        (_report(), _report(""), False, "the tool ran no test in this file"),
        ("NO REPORT", _report(""), False, "No report for tests/test_a.py"),
        (_report(ASSERT), _report(), False, "the tool ran no test in this file"),
        (_report(ASSERT), _report("<skipped/>"), False, "the tool ran no test in this file"),
        (_report(ASSERT), "NO REPORT", False, "No report for tests/test_a.py"),
        (_report(ASSERT), _report(ASSERT), False, "still fails after the fix"),
    ],
)
def test_a_fix_is_proved_only_by_an_expected_failure_then_a_pass(
    git_repo: Path, before: str, after: str, passed: bool, said: str
) -> None:
    command = json.dumps([sys.executable, "-c", FIXABLE, "{path}"])
    kinds = (
        f'\n[[runners]]\nprefix = "tests/"\ncwd = "."\ncommand = {command}\njunit = ["{{junit}}"]\n'
    )
    project = _project(git_repo, kinds)
    _add(git_repo, {"other.txt": "x"})
    _add(git_repo, {"tests/test_a.py": f"{before}|{after}", "fix.txt": "done"})

    result = check_regression(git_repo, project, fix_sha="HEAD", test_path="tests/test_a.py")

    assert (result.passed, said in result.message) == (passed, True), result.message


@pytest.mark.spec064_AC11
def test_a_fix_is_proved_with_the_kind_that_fits_the_file_name(git_repo: Path) -> None:
    project = _project(git_repo, _kind("tests/", 'files = ["*.spec.ts"]\n'))
    _add(git_repo, {"tests/test_a.py": _report(ASSERT)})

    result = check_regression(git_repo, project, fix_sha="HEAD", test_path="tests/test_a.py")

    assert "No test runner in the project settings for tests/test_a.py" in result.message


@pytest.mark.spec064_AC1
def test_the_first_kind_that_fits_a_file_runs_it(git_repo: Path) -> None:
    project = _project(git_repo, _kind("tests/", BROWSER) + _kind("tests/"))

    assert kind_for("tests/a.spec.ts", project.runners) == project.runners[0]
    assert kind_for("tests/sub/test_a.py", project.runners) == project.runners[1]
    assert kind_for("testsx/test_a.py", project.runners) is None


def test_a_report_is_read_case_by_case() -> None:
    text = f'<testsuite><testcase classname="a.B" name="t">{ASSERT}</testcase></testsuite>'

    cases = read_cases(text) or []

    assert [(c.name, c.outcome, c.message) for c in cases] == [("a.B.t", "failed", "assert 1 == 2")]


def _written(root: Path, stacks: tuple[str, ...], tests: tuple[str, ...]) -> str:
    """The settings file setup would write for a project with these stacks and test folders."""
    found = template_dir()
    assert found
    answers = Answers("acme/shop", "shop", stacks, tests, (), ())
    changes = plan_files(root, found, answers, "0.2.0")
    return next(c.content for c in changes if c.path == ".harness/project.toml")


@pytest.mark.spec064_AC9
def test_setup_writes_a_filled_in_kind_of_test_for_each_language(tmp_path: Path) -> None:
    for path in ("api/pyproject.toml", "api/tests/test_a.py"):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text("", encoding="utf-8")
    for path in ("web/package.json", "web/tests/a.test.ts"):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text("{}", encoding="utf-8")

    text = _written(tmp_path, ("python", "typescript-react"), ("api/tests/", "web/tests/"))

    project = parse_project(text, tmp_path)
    assert [(r.name, r.prefix, r.cwd) for r in project.runners] == [
        ("Python tests", "api/tests/", "api"),
        ("TypeScript tests", "web/tests/", "web"),
    ]
    assert [r.files for r in project.runners] == [("test_*.py",), ("*.test.ts", "*.test.tsx")]
    assert all(r.writes_report for r in project.runners)


@pytest.mark.spec064_AC9
@pytest.mark.parametrize("stacks", [(), ("python",)])
def test_setup_always_shows_a_browser_example_as_a_comment(
    tmp_path: Path, stacks: tuple[str, ...]
) -> None:
    text = _written(tmp_path, stacks, ())

    assert len(parse_project(text, tmp_path).runners) == len(stacks)
    example = text.split("# A browser testing tool")[1].split("\n\n")[0]
    lines = [line.removeprefix("# ") for line in example.splitlines()[1:]]
    table = "\n".join(lines[lines.index("[[runners]]") :])
    [browser] = read_runners(tomllib.loads(table)["runners"])
    assert browser.files == ("*.spec.ts",)
    assert browser.writes_report
    assert browser.errors_expected


@pytest.mark.spec064_AC4
def test_fixed_values_reach_a_test_in_a_container_but_not_its_install(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_a.py").write_text("", encoding="utf-8")
    monkeypatch.setattr("vidhi.services.container_runs.export_commit", lambda *args: None)
    boxes: list[docker.Box] = []

    def run(box: docker.Box, seconds: int) -> docker.Ran:
        """Note the container and say it ended well."""
        boxes.append(box)
        return docker.Ran(0)

    monkeypatch.setattr(docker, "run", run)
    monkeypatch.setattr(docker, "available", lambda: True)
    monkeypatch.setattr(docker, "overlay", lambda *folders: nullcontext("volume"))
    env = {"REPORT_AT": "{junit}", "DB_PASSWORD": "made-up"}
    runner = Runner("tests/", ".", ("tool", "{path}"), install=("fetch",), env=env)
    runs = ContainerRuns("image")
    try:
        runs.prepare(tmp_path, runner, seconds=60)
        runs.run_file(tmp_path, runner, "tests/test_a.py", seconds=60)
    finally:
        runs.close()

    install, test = boxes
    assert install.env == ()
    assert test.env == (("REPORT_AT", "/report/report.xml"), ("DB_PASSWORD", "made-up"))
    assert "DB_PASSWORD=made-up" in docker._options(test)  # pyright: ignore[reportPrivateUsage]


@pytest.mark.spec064_AC3
def test_a_changed_test_file_that_adds_no_test_is_not_a_new_test(git_repo: Path) -> None:
    project = _project(git_repo, _kind())
    _add(git_repo, {"tests/test_a.py": _report(ASSERT)})
    base = _add(git_repo, {"tests/test_a.py": _report(ASSERT) + "\n"})

    result = red_check(git_repo, project, base=base)

    assert result.problems == (
        "No new tests were found. Looked for test_*.py, *.test.ts, *.test.tsx in tests/.",
    )


@pytest.mark.spec064_AC5
def test_a_python_test_is_named_without_its_file_twice(git_repo: Path) -> None:
    inner = f'<testcase classname="tests.test_a" name="test_login">{MISSING}</testcase>'

    result = _red(git_repo, _kind(), {"tests/test_a.py": f"<testsuite>{inner}</testsuite>"})

    assert result.problems[0].startswith("tests/test_a.py::test_login: not an expected failure")


@pytest.mark.spec064_AC11
@pytest.mark.parametrize(
    ("after", "exit_code", "said"),
    [
        (_report("<skipped/>", ""), 0, "t0 failed before the fix and did not run after it"),
        (_report(""), 1, "still fails after the fix"),
    ],
)
def test_the_failing_test_must_run_and_the_tool_must_be_content(
    after: str, exit_code: int, said: str
) -> None:
    kind = Runner("tests/", ".", ("tool",))
    failed = failed_before(FileRun(False, _report(ASSERT, "")), kind, "tests/test_a.py")

    problem = after_problem(FileRun(exit_code == 0, after), kind, "tests/test_a.py", failed.names)

    assert said in problem


@pytest.mark.spec064_AC5
def test_an_empty_mark_accepts_nothing() -> None:
    kind = Runner("tests/", ".", ("tool",), expected_types=("",), expected_messages=("",))

    assert unexpected(Case("t", "failed", "TypeError", "boom"), kind)


@pytest.mark.spec064_AC1
def test_a_folder_is_a_whole_folder() -> None:
    kind = Runner("tests", ".", ("tool",))

    assert kind_for("tests/test_a.py", (kind,)) == kind
    assert kind_for("testsx/test_a.py", (kind,)) is None


@pytest.mark.spec064_AC4
def test_the_fixed_values_come_from_the_default_branch(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _project(git_repo, _kind(extra='env = { NAME = "main" }\n'))
    text = (git_repo / ".harness" / "project.toml").read_text(encoding="utf-8")

    class DefaultBranch:
        """Gives the settings of the default branch."""

        def get_text(self, address: str) -> str:
            """The settings file."""
            return text

    monkeypatch.setattr("vidhi.services.test_settings.uses_containers", lambda: True)
    monkeypatch.setattr("vidhi.services.test_settings.client_for", lambda project: DefaultBranch())
    changed = replace(project, runners=(replace(project.runners[0], env={"NAME": "branch"}),))

    assert settings_for_tests(changed).runners[0].env == {"NAME": "main"}


@pytest.mark.spec064_AC9
def test_setup_finds_the_test_folder_of_each_language_in_its_own_project(tmp_path: Path) -> None:
    for path in ("api/pyproject.toml", "web/package.json"):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text("{}", encoding="utf-8")

    text = _written(tmp_path, ("python", "typescript-react"), ("api/tests/",))

    runners = parse_project(text, tmp_path).runners
    assert [(r.prefix, r.cwd) for r in runners] == [("api/tests/", "api"), ("web/tests/", "web")]


@pytest.mark.spec064_AC9
def test_install_commands_can_be_given_by_the_name_of_a_kind(git_repo: Path) -> None:
    _project(git_repo, _kind(extra='name = "one"\n') + _kind(extra='name = "two"\n'))
    asked: list[str] = []

    class Asker:
        """Takes the given answers."""

        out: TextIO = io.StringIO()
        no_input = True

        def text(self, label: str, flag: str, given: str | None, default: str | None) -> str:
            """The given answer."""
            asked.append(label)
            return given or default or ""

        def confirm(self, prompt: str, yes: bool) -> bool:
            """Never."""
            return False

    check_image_answers(git_repo, None, ["two=npm ci"])
    ImageSetup(Asker(), git_repo, None, yes=True).run("none", ["two=npm ci"])

    assert [r.install for r in load_project(git_repo).runners] == [(), ("npm", "ci")]
    installs = [label for label in asked if label.startswith("Install")]
    assert installs == ["Install command for two in tests/ (none if the image holds what it needs)"]
