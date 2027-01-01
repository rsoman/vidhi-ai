"""Shared fixtures: an example project, so tests never depend on the real project's settings."""

import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest

from vidhi.adapters import registry
from vidhi.services import guard_sign, plugin_check, sign_in

EXAMPLE_SETTINGS = """
[project]
id = "example"
repository = "acme/example"
owner_variable = "HARNESS_OWNER"
model = "sonnet"

[paths]
forbidden = ["harness/", ".harness/", ".github/", ".claude/", "CLAUDE.md", "docs/adr/",
             "docs/product/generated/", "docs/system/generated/", ".env*"]
owner_only = ["backend/src/app/llm/"]
tests = ["backend/tests/", "frontend/src/*.test.ts"]
secrets = ["config/credentials.json"]

[roles.product-owner]
write = ["specs/", "docs/product/"]

[roles.engineer]
write = ["backend/", "frontend/", "docs/plans/", "docs/system/"]

[roles.lead-engineer]
write = []

[roles.qa]
write = []

[caps]
implement = 60

[[runners]]
# Runs one test file: {path} is the file's path relative to cwd.
prefix = "pkg/"
cwd = "pkg"
command = ["python3", "{path}"]
"""


def walkthrough_text() -> str:
    """A walkthrough with every part it needs."""
    names = (
        "What you can do now",
        "How it works",
        "Decisions and trade-offs",
        "What could break it",
        "Tests",
        "Asks for you",
        "Where to look",
    )
    return "# Walkthrough\n\n" + "".join(f"## {name}\n\nSome words.\n\n" for name in names)


def plan_opening() -> str:
    """A plan's page for the owner and build sheet, up to its promises, a few words in each part."""
    page = ("The problem", "How it will work", "What you see, risk and pay", "Choices", "Not tried")
    sheet = (
        "How it works",
        "Approaches",
        "The choice",
        "Design",
        "What could break it",
        "Reuse",
        "Walkthrough of one case",
        "Rules applied",
        "Parts",
    )
    first = "".join(f"### {name}\n\nSome words.\n\n" for name in page)
    rest = "".join(f"## {name}\n\nSome words.\n\n" for name in sheet)
    return f"## For the owner\n\n{first}## Build sheet\n\n{rest}"


def issue_body(notes: str) -> str:
    """A body with every part an issue needs, ending in the given technical notes."""
    names = ("In short", "What happens today", "Why it matters", "What should happen", "Done when")
    parts = [f"## {name}\n\nSome plain words." for name in names]
    return "\n\n".join([*parts, f"## Technical notes\n\n{notes}"])


def name_default_image(root: Path) -> None:
    """Give a project copied from the template the default image that setup writes."""
    path = root / ".harness" / "project.toml"
    text = path.read_text(encoding="utf-8")
    assert "[tests]\n" in text
    image = "python:3.13@sha256:" + "f" * 64
    path.write_text(text.replace("[tests]\n", f'[tests]\nimage = "{image}"\n'), encoding="utf-8")


def write_settings(root: Path, extra: str = "") -> None:
    """Write the example settings into root/.harness/project.toml, with extra TOML appended (for
    example one more [[runners]] entry)."""
    (root / ".harness").mkdir(parents=True, exist_ok=True)
    (root / ".harness" / "project.toml").write_text(EXAMPLE_SETTINGS + extra, encoding="utf-8")


# A stand-in test tool for proving fixes: it runs the file and writes a report of how it ended.
REPORTING_TOOL = """
import runpy, sys
from xml.sax.saxutils import quoteattr
said = ""
try:
    runpy.run_path(sys.argv[1], run_name="__main__")
except SystemExit as stop:
    said = "assert exit" if stop.code else ""
except AssertionError:
    said = "AssertionError"
except Exception as error:
    said = f"{type(error).__name__}: {error}"
failure = f"<failure message={quoteattr(said)}/>" if said else ""
with open(sys.argv[2], "w", encoding="utf-8") as report:
    report.write(f'<testsuite><testcase name="t">{failure}</testcase></testsuite>')
sys.exit(1 if said else 0)
"""


def write_reports(root: Path) -> None:
    """Change the example kind of test so that any Python file in it is a test and a report is
    written."""
    path = root / ".harness" / "project.toml"
    text = path.read_text(encoding="utf-8")
    old = 'command = ["python3", "{path}"]\n'
    new = (
        f'command = ["python3", "-c", {json.dumps(REPORTING_TOOL)}, "{{path}}"]\n'
        'junit = ["{junit}"]\nfiles = ["*.py"]\n'
    )
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


@pytest.fixture
def example_repo(tmp_path: Path) -> Path:
    """A folder with the example project settings (not a git repository)."""
    write_settings(tmp_path)
    return tmp_path


def git(root: Path, *args: str) -> str:
    """Run a git command in the folder and return what it prints."""
    result = subprocess.run(
        ["git", "-C", str(root), *args], check=True, capture_output=True, text=True
    )
    return result.stdout.strip()


@pytest.fixture
def git_repo(tmp_path: Path) -> Path:
    """An empty git repository with a fixed identity, so commits work in CI."""
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "test@example.invalid")
    git(tmp_path, "config", "user.name", "Test")
    git(tmp_path, "config", "commit.gpgsign", "false")
    write_settings(tmp_path)
    return tmp_path


@pytest.fixture(autouse=True)
def plugin_loads(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pretend the vidhi plugin loads in every test, so tests never start the real Claude Code.
    Tests of the plugin check replace this."""
    init = {"type": "system", "subtype": "init", "plugins": [{"name": "vidhi"}]}
    monkeypatch.setattr(plugin_check, "PREFLIGHT", lambda command, env: json.dumps(init))


@pytest.fixture(autouse=True)
def claude_sign_in(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every test runs on a subscription token, whatever this computer has, and never asks the
    real Claude Code who is signed in.
    """
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "test-token")
    monkeypatch.setattr(sign_in, "SAVED", lambda environ: "claude.ai")


REAL_SIGN_CHECK = guard_sign.was_called


@pytest.fixture(autouse=True)
def guard_starts(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pretend the guard was called in every run, because a stand-in for Claude calls no hook.
    Tests of that check use guard_really_checked."""
    monkeypatch.setattr(guard_sign, "was_called", lambda env: True)


@pytest.fixture
def guard_really_checked(guard_starts: None, monkeypatch: pytest.MonkeyPatch) -> None:
    """Look for the guard's sign as in a real run."""
    monkeypatch.setattr(guard_sign, "was_called", REAL_SIGN_CHECK)


def pytest_configure(config: pytest.Config) -> None:
    """Register the @ACn tags from feature files, so each test is traceable to its spec AC."""
    config.addinivalue_line("markers", "spec-044: scenarios of spec 044")
    config.addinivalue_line("markers", "spec-050: scenarios of spec 050")
    for number in range(1, 200):
        for spec in (
            "049",
            "050",
            "051",
            "052",
            "053",
            "054",
            "055",
            "056",
            "057",
            "058",
            "059",
            "073",
            "074",
            "077",
            "078",
            "079",
            "080",
            "081",
            "082",
            "083",
        ):
            config.addinivalue_line(
                "markers", f"spec{spec}_AC{number}: spec {spec} acceptance criterion {number}"
            )
        config.addinivalue_line(
            "markers", f"spec044_AC{number}: spec 044 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec043_AC{number}: spec 043 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec045_AC{number}: spec 045 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec046_AC{number}: spec 046 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec047_AC{number}: spec 047 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec048_AC{number}: spec 048 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec012_AC{number}: spec 012 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec013_AC{number}: spec 013 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec011_AC{number}: spec 011 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec005_AC{number}: spec 005 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec042_AC{number}: spec 042 acceptance criterion {number}"
        )
        config.addinivalue_line("markers", f"AC{number}: spec 002 acceptance criterion {number}")
        config.addinivalue_line(
            "markers", f"spec001_AC{number}: spec 001 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec003_AC{number}: spec 003 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec004_AC{number}: spec 004 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec007_AC{number}: spec 007 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec008_AC{number}: spec 008 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec010_AC{number}: spec 010 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec016_AC{number}: spec 016 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec009_AC{number}: spec 009 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec014_AC{number}: spec 014 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec017_AC{number}: spec 017 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec018_AC{number}: spec 018 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec019_AC{number}: spec 019 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec020_AC{number}: spec 020 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec021_AC{number}: spec 021 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec022_AC{number}: spec 022 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec023_AC{number}: spec 023 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec024_AC{number}: spec 024 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec025_AC{number}: spec 025 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec026_AC{number}: spec 026 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec027_AC{number}: spec 027 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec028_AC{number}: spec 028 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec029_AC{number}: spec 029 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec030_AC{number}: spec 030 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec031_AC{number}: spec 031 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec032_AC{number}: spec 032 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec033_AC{number}: spec 033 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec034_AC{number}: spec 034 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec035_AC{number}: spec 035 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec036_AC{number}: spec 036 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec040_AC{number}: spec 040 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec041_AC{number}: spec 041 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec037_AC{number}: spec 037 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec038_AC{number}: spec 038 acceptance criterion {number}"
        )
        config.addinivalue_line(
            "markers", f"spec039_AC{number}: spec 039 acceptance criterion {number}"
        )


def pytest_sessionstart(session: pytest.Session) -> None:
    """Register more criterion marks before any test is collected."""
    session.config.addinivalue_line("markers", "spec-067: scenarios of spec 067")
    session.config.addinivalue_line("markers", "spec-069: scenarios of spec 069")
    session.config.addinivalue_line("markers", "spec-070: scenarios of spec 070")
    session.config.addinivalue_line("markers", "spec-071: scenarios of spec 071")
    session.config.addinivalue_line("markers", "spec-072: scenarios of spec 072")
    for number in range(1, 14):
        session.config.addinivalue_line(
            "markers", f"spec067_AC{number}: spec 067 acceptance criterion {number}"
        )
    for number in range(1, 14):
        session.config.addinivalue_line(
            "markers", f"spec063_AC{number}: spec 063 acceptance criterion {number}"
        )
    for number in range(1, 12):
        session.config.addinivalue_line(
            "markers", f"spec064_AC{number}: spec 064 acceptance criterion {number}"
        )
    for number in range(1, 12):
        session.config.addinivalue_line(
            "markers", f"spec065_AC{number}: spec 065 acceptance criterion {number}"
        )
    for number in range(1, 13):
        session.config.addinivalue_line(
            "markers", f"spec068_AC{number}: spec 068 acceptance criterion {number}"
        )


@pytest.fixture(autouse=True)
def on_this_computer(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every test acts as if it runs on a computer, also in CI, unless it says otherwise."""
    for name in ("GITHUB_ACTIONS", "VIDHI_ISOLATE"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture(autouse=True)
def no_image_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    """No test asks a real image registry: every tag has one build, made just now."""

    def newest(image: object, *, digest: str = "") -> registry.Build:
        """The build asked for, or the only one there is."""
        return registry.Build(digest or "sha256:" + "f" * 64, datetime.now(UTC))

    # A test of the registry itself imports look_up by name, which this does not change.
    monkeypatch.setattr(registry, "look_up", newest)


@pytest.fixture(autouse=True)
def transcripts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The folder transcripts are saved in for this test, set the way a person would set it.

    Autouse for every test, so no test writes into the real home folder (harness-step saves a
    transcript on every run).
    """
    folder = tmp_path / "transcripts"
    monkeypatch.setenv("VIDHI_TRANSCRIPTS_DIR", str(folder))
    return folder


@pytest.fixture(autouse=True)
def no_agent_app(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove the owner's own agent App settings for every test.

    The owner's machine has VIDHI_AGENT_KEY_FILE and VIDHI_AGENT_APP_ID set (ADR 0001 section 6);
    left in place, every harness-step test would try to mint a real token from GitHub. Tests that
    need them set them themselves.
    """
    for name in ("VIDHI_AGENT_KEY_FILE", "VIDHI_AGENT_APP_ID", "VIDHI_AGENT_TOKEN"):
        monkeypatch.delenv(name, raising=False)
