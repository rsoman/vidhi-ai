"""Test images: what a registry says of them, what setup writes and what the health check says."""

import io
import tomllib
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from tests.ghfake import FakeGh
from vidhi.adapters.registry import Build, RegistryError, look_up
from vidhi.cli.setup import run
from vidhi.core.images import ImageName, parse_image
from vidhi.services.doctor import check_project, diagnose

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "rules"
TEMPLATE = ROOT / "project-template"
VERSION = "0.2.0"
NEW = "sha256:" + "b" * 64
OLD = "sha256:" + "a" * 64
NOW = datetime(2026, 12, 25, tzinfo=UTC)


# The registry ------------------------------------------------------------------------------------


def _registry(created: str = "2026-12-01T00:00:00Z") -> tuple[httpx.MockTransport, list[str]]:
    """A registry that asks for a token and holds one image for two kinds of computer."""
    asked: list[str] = []
    index = {
        "manifests": [
            {"digest": "sha256:arm", "platform": {"os": "linux", "architecture": "arm64"}},
            {"digest": "sha256:amd", "platform": {"os": "linux", "architecture": "amd64"}},
        ]
    }

    def answer(request: httpx.Request) -> httpx.Response:
        """Answer one request as a registry does."""
        url = str(request.url)
        asked.append(url)
        if request.url.host == "auth.example":
            return httpx.Response(200, json={"token": "t"})
        if request.headers.get("authorization") != "Bearer t":
            challenge = 'Bearer realm="https://auth.example/token",service="s",scope="pull"'
            return httpx.Response(401, headers={"www-authenticate": challenge})
        if url.endswith("/blobs/sha256:config"):
            return httpx.Response(200, json={"created": created})
        if url.endswith("/manifests/sha256:amd"):
            return httpx.Response(200, json={"config": {"digest": "sha256:config"}})
        return httpx.Response(200, json=index, headers={"docker-content-digest": NEW})

    return httpx.MockTransport(answer), asked


@pytest.mark.spec063_AC10
@pytest.mark.parametrize(
    ("name", "address"),
    [
        ("python:3.13", "https://registry-1.docker.io/v2/library/python/manifests/3.13"),
        ("astral/uv:latest", "https://registry-1.docker.io/v2/astral/uv/manifests/latest"),
        (
            "mcr.microsoft.com/playwright:v1.66.1-noble",
            "https://mcr.microsoft.com/v2/playwright/manifests/v1.66.1-noble",
        ),
    ],
)
def test_the_digest_and_build_date_come_from_the_images_registry(name: str, address: str) -> None:
    """A token is fetched when asked for, and the date is that of the Linux build."""
    transport, asked = _registry()

    build = look_up(parse_image(name), transport=transport)

    assert asked[0] == address
    assert build == Build(NEW, datetime(2026, 12, 1, tzinfo=UTC))


@pytest.mark.spec063_AC10
def test_a_registry_that_cannot_be_reached_is_an_error() -> None:
    """No digest is made up."""

    def refuse(request: httpx.Request) -> httpx.Response:
        """Fail to connect."""
        raise httpx.ConnectError("no connection")

    with pytest.raises(RegistryError):
        look_up(parse_image("python:3.13"), transport=httpx.MockTransport(refuse))


# Setup -------------------------------------------------------------------------------------------


class Registry:
    """Stands in for the registries: every tag has one digest, and pinned builds have a date."""

    def __init__(self, *, down: bool = False, built: datetime | None = NOW):
        """Say how the registry behaves."""
        self.down, self.built = down, built

    def __call__(self, image: object, *, digest: str = "") -> Build:
        """The newest build of the tag, or the build of the digest asked for."""
        if self.down:
            raise RegistryError("down")
        return Build(digest or NEW, self.built)


class Script:
    """Typed answers by a part of the prompt, else Enter; every prompt is kept."""

    def __init__(self, answers: dict[str, str]):
        """Hold the answers."""
        self.answers, self.prompts = answers, list[str]()

    def __call__(self, prompt: str) -> str:
        """Answer one prompt."""
        self.prompts.append(prompt)
        return next((value for key, value in self.answers.items() if key in prompt), "")


RUNNERS = """
[[runners]]
prefix = "tests/"
cwd = "."
command = ["pytest", "{path}"]

[[runners]]
prefix = "web/"
cwd = "web"
image = "node:24@sha256:%s"
command = ["npx", "vitest", "{path}"]
""" % ("a" * 64)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A Python project already set up, with two kinds of test."""
    import subprocess

    root = tmp_path / "shop"
    root.mkdir()
    subprocess.run(["git", "-C", str(root), "init", "-q"], check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(root), "remote", "add", "origin", "https://github.com/acme/shop.git"],
        check=True,
    )
    _setup(root, Script({}), "--image", "none", "--yes")
    settings = root / ".harness" / "project.toml"
    settings.write_text(settings.read_text(encoding="utf-8") + RUNNERS, encoding="utf-8")
    return root


def _setup(
    root: Path, script: Script, *args: str, registry: Registry | None = None
) -> tuple[int, str]:
    """Run harness-init with the files and settings answered; return its code and output."""
    out = io.StringIO()
    answers = {"Write these": "y", "GitHub settings": "manual", "Required": "none"}
    answers |= {
        "Stack": "python",
        "Test folders": "tests/",
        "Protected": "none",
        "Approvers": "acme",
    }
    script.answers = answers | script.answers
    code = run(
        list(args),
        cwd=root,
        out=out,
        ask=script,
        gh=FakeGh(),
        environ={},
        template_dir=TEMPLATE,
        rules_dir=RULES,
        version=VERSION,
        look_up=registry or Registry(),
    )
    return code, out.getvalue()


def _settings(root: Path) -> dict[str, object]:
    """The written settings, parsed."""
    return tomllib.loads((root / ".harness" / "project.toml").read_text(encoding="utf-8"))


@pytest.mark.spec063_AC10
def test_setup_suggests_an_image_and_writes_its_digest(repo: Path) -> None:
    """The owner types no digest: Enter takes the suggestion."""
    script = Script({})

    code, out = _setup(repo, script)

    assert code == 0, out
    assert any("Test image" in prompt and "python:3.13" in prompt for prompt in script.prompts)
    assert _settings(repo)["tests"] == {"image": f"python:3.13@{NEW}"}


@pytest.mark.spec063_AC10
def test_an_older_digest_is_replaced_only_on_a_yes(repo: Path) -> None:
    """The change is shown and written on yes."""
    before = _settings(repo)["runners"]

    _setup(repo, Script({"newer build": "n"}))
    assert _settings(repo)["runners"][1]["image"] == before[1]["image"]  # type: ignore[index]

    script = Script({"newer build": "y"})
    _setup(repo, script)

    assert "node:24 has a newer build. Write its digest? [y/N]: " in script.prompts
    assert _settings(repo)["runners"][1]["image"] == f"node:24@{NEW}"  # type: ignore[index]


@pytest.mark.spec063_AC10
def test_setup_asks_for_each_install_command_once(repo: Path) -> None:
    """An answer is written, also "none", so it is not asked again."""
    first = Script({"Install command for tests/": "uv sync --locked"})
    _setup(repo, first, "--image", "python:3.13")
    second = Script({})
    _setup(repo, second)

    runners = _settings(repo)["runners"]
    assert [r["install"] for r in runners] == [["uv", "sync", "--locked"], []]  # type: ignore[union-attr]
    assert not [prompt for prompt in second.prompts if "Install command" in prompt]


@pytest.mark.spec063_AC10
def test_every_image_answer_can_be_given_up_front(repo: Path) -> None:
    """With no questions, flags say the image, the install commands and the yes."""
    code, out = _setup(
        repo,
        Script({}),
        "--no-input",
        "--yes",
        "--github",
        "manual",
        "--stack",
        "python",
        "--tests",
        "tests/",
        "--protected",
        "none",
        "--approvers",
        "acme",
        "--checks",
        "none",
        "--id",
        "shop",
        "--image",
        "python:3.12",
        "--install",
        "tests/=pip install -e .",
    )

    assert code == 0, out
    assert _settings(repo)["tests"] == {"image": f"python:3.12@{NEW}"}
    assert _settings(repo)["runners"][0]["install"] == ["pip", "install", "-e", "."]  # type: ignore[index]


@pytest.mark.spec063_AC10
def test_without_a_connection_no_image_is_written(repo: Path) -> None:
    """Setup says what happens next and writes nothing for the image."""
    code, out = _setup(repo, Script({}), registry=Registry(down=True))

    assert (
        "The digest of python:3.13 could not be looked up, so no image was written. The health "
        "check will fail until you run this command again with a connection." in out
    )
    assert "image" not in _settings(repo)["tests"]  # type: ignore[operator]
    assert code == 1


# The health check --------------------------------------------------------------------------------


@pytest.mark.spec063_AC10
def test_the_health_check_names_each_kind_of_test_with_no_image(repo: Path) -> None:
    """Only a kind of test without a pinned image of its own or the default is named."""
    problems = check_project(repo, generic_dir=RULES, running_version=VERSION)

    assert problems == [
        "No test image with a digest is set for tests/. Run the setup command (harness-init)."
    ]


@pytest.mark.spec063_AC10
def test_a_project_without_the_harness_workflows_needs_no_image(repo: Path) -> None:
    """Its tests never run in containers."""
    for workflow in (repo / ".github" / "workflows").glob("*.yml"):
        workflow.unlink()

    problems = check_project(repo, generic_dir=RULES, running_version=VERSION)

    assert not [problem for problem in problems if "test image" in problem]


@pytest.mark.spec063_AC13
@pytest.mark.parametrize(
    ("days", "newest", "said"),
    [
        (
            75,
            NEW,
            "Warning: the test image node:24 was built 75 days ago. Run the setup command "
            "(harness-init) to update it.",
        ),
        (
            75,
            OLD,
            "Warning: the test image node:24 was built 75 days ago and has no newer build. "
            "Choose a newer version.",
        ),
        (60, NEW, None),
        (None, NEW, "The age of the test image node:24 was not checked."),
    ],
)
def test_the_health_check_warns_about_an_old_image_without_failing(
    repo: Path, monkeypatch: pytest.MonkeyPatch, days: int | None, newest: str, said: str | None
) -> None:
    """The warning names what to do, and the check still passes."""
    _setup(repo, Script({}))
    built = None if days is None else datetime.now(UTC) - timedelta(days=days)

    def registry(image: ImageName, *, digest: str = "") -> Build:
        """The pinned build and its date, and what the tag points to now."""
        return Build(digest or (newest if image.tag == "24" else OLD), built)

    monkeypatch.setattr("vidhi.adapters.registry.look_up", registry)

    outcome = diagnose(repo, generic_dir=RULES, running_version=VERSION)

    lines = [line.text for line in outcome.lines if "node:24" in line.text]
    assert lines == ([said] if said else [])
    assert outcome.code == 0, outcome.stderr


@pytest.mark.spec063_AC13
def test_on_github_the_warning_shows_on_the_checks(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """GitHub shows a line that starts this way on the pull request's checks."""
    _setup(repo, Script({}))
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setattr("vidhi.adapters.registry.look_up", Registry(down=True))

    outcome = diagnose(repo, generic_dir=RULES, running_version=VERSION)

    assert "::warning::The age of the test image node:24 was not checked." in [
        line.text for line in outcome.lines
    ]
