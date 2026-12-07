"""Step definitions for features/secrets.feature (spec 001 AC25, ADR 0001 section 3)."""

from pathlib import Path

from pytest_bdd import parsers, scenarios, when

from vidhi.guard import Decision, decide
from vidhi.project import Project

scenarios("secrets.feature")


@when(parsers.parse('it reads the home file "{path}"'), target_fixture="decision")
def reads_home(project: Project, role: str | None, path: str) -> Decision:
    return decide(role, "Read", {"file_path": str(Path.home() / path)}, project)


@when(parsers.parse('it searches with Grep path "{path}"'), target_fixture="decision")
def grep_path(project: Project, role: str | None, path: str) -> Decision:
    return decide(role, "Grep", {"pattern": "TOKEN", "path": str(project.root / path)}, project)


@when(parsers.parse('it searches with Grep glob "{glob}"'), target_fixture="decision")
def grep_glob(project: Project, role: str | None, glob: str) -> Decision:
    return decide(role, "Grep", {"pattern": "KEY", "glob": glob}, project)


@when(parsers.parse('it searches with Glob pattern "{pattern}"'), target_fixture="decision")
def glob_pattern(project: Project, role: str | None, pattern: str) -> Decision:
    return decide(role, "Glob", {"pattern": pattern}, project)


@when(parsers.parse('it reads the absolute path "{path}"'), target_fixture="decision")
def reads_absolute(project: Project, role: str | None, path: str) -> Decision:
    return decide(role, "Read", {"file_path": path.replace("\\\\", "\\")}, project)


@when(parsers.parse('it runs a python heredoc that opens "{path}"'), target_fixture="decision")
def heredoc(project: Project, role: str | None, path: str) -> Decision:
    command = f"python3 - <<'EOF'\nprint(open('{path}').read())\nEOF"
    return decide(role, "Bash", {"command": command}, project)
