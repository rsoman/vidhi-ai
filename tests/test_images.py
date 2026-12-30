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
from vidhi.core.images import ImageName, parse_image, suggested_image
from vidhi.core.project import Runner, load_project
from vidhi.core.release_notes import must_do
from vidhi.services.doctor import check_project, diagnose
from vidhi.services.images import IMAGE_NOTE, missing_images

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
    # In place of the kinds of test that setup wrote.
    written = settings.read_text(encoding="utf-8").split("\n[[runners]]")[0]
    settings.write_text(written + "\n" + RUNNERS, encoding="utf-8")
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
        (
            61,
            NEW,
            "Warning: the test image node:24 was built 61 days ago. Run the setup command "
            "(harness-init) to update it.",
        ),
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


# Answers and settings that cannot be used ---------------------------------------------------------

QUIET = (
    "--no-input", "--yes", "--github", "manual", "--stack", "python", "--tests", "tests/",
    "--protected", "none", "--approvers", "acme", "--checks", "none", "--id", "shop",
)  # fmt: skip


@pytest.mark.spec063_AC10
@pytest.mark.parametrize(
    ("flag", "value"),
    [
        ("--install", 'tests/=sh -c "a'),
        ("--install", "nowhere/=npm ci"),
        ("--install", "npm ci"),
        ("--image", ".x:1"),
        ("--image", "python:3.13@sha256:short"),
        ("--image", "python:3.13\n::error::x"),
    ],
)
def test_an_answer_that_cannot_be_used_stops_setup_before_it_writes(
    repo: Path, flag: str, value: str
) -> None:
    """Nothing is dropped without a word, and nothing is half written."""
    before = (repo / ".harness" / "project.toml").read_bytes()

    code, out = _setup(repo, Script({}), *QUIET, flag, value)

    assert code == 2, out
    assert "Nothing written." in out
    assert (repo / ".harness" / "project.toml").read_bytes() == before


@pytest.mark.spec063_AC10
def test_a_typed_install_command_that_cannot_be_read_is_not_written(repo: Path) -> None:
    """Setup says so and goes on."""
    code, out = _setup(repo, Script({"Install command for tests/": 'sh -c "a'}))

    assert "That command could not be read" in out, code
    assert "install" not in _settings(repo)["runners"][0]  # type: ignore[index]


@pytest.mark.spec063_AC10
def test_an_image_given_up_front_is_written_though_no_kind_of_test_needs_it(repo: Path) -> None:
    """Also when every kind of test has its own image."""
    path = repo / ".harness" / "project.toml"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace('cwd = "."', 'cwd = "."\nimage = "python:3.12"'), encoding="utf-8")

    _setup(repo, Script({}), *QUIET, "--image", "python:3.13")

    assert _settings(repo)["tests"] == {"image": f"python:3.13@{NEW}"}


@pytest.mark.spec063_AC10
def test_a_comment_and_windows_line_ends_stay(repo: Path) -> None:
    """Only the value changes."""
    path = repo / ".harness" / "project.toml"
    text = path.read_text(encoding="utf-8").replace('a" * 64', "")
    text = text.replace('image = "node:24@', 'image = "node:24@').replace(
        "a" * 64 + '"', "a" * 64 + '"  # the web one'
    )
    path.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))

    _setup(repo, Script({"newer build": "y"}))

    written = path.read_bytes()
    assert f'image = "node:24@{NEW}"  # the web one\r\n'.encode() in written
    assert written.count(b"\n") == written.count(b"\r\n")


@pytest.mark.spec063_AC10
def test_a_setting_written_in_an_unusual_way_is_left_and_named(repo: Path) -> None:
    """The owner is told the line to set, and the file is not changed."""
    path = repo / ".harness" / "project.toml"
    text = path.read_text(encoding="utf-8").replace('image = "node', '"image" = "node')
    path.write_text(text, encoding="utf-8")

    _, out = _setup(repo, Script({"newer build": "y"}))

    told = f'Set it by hand in .harness/project.toml: image = "node:24@{NEW}"'
    assert f"{told} under [[runners]] number 2" in out
    assert f'"image" = "node:24@{OLD}"' in path.read_text(encoding="utf-8")


@pytest.mark.spec063_AC10
def test_an_image_is_replaced_only_on_a_yes(repo: Path) -> None:
    """Naming another image for a project that has one asks first."""
    _setup(repo, Script({}))

    _setup(repo, Script({"Replace": "n"}), "--image", "python:3.12")
    assert _settings(repo)["tests"] == {"image": f"python:3.13@{NEW}"}
    _setup(repo, Script({"Replace": "y"}), "--image", "python:3.12")
    assert _settings(repo)["tests"] == {"image": f"python:3.12@{NEW}"}


@pytest.mark.spec063_AC10
def test_with_no_questions_an_install_command_not_given_is_left_out(repo: Path) -> None:
    """A file that says nothing about installing stays so."""
    _setup(repo, Script({}), *QUIET)

    assert all("install" not in runner for runner in _settings(repo)["runners"])  # type: ignore[union-attr]


@pytest.mark.spec063_AC10
@pytest.mark.parametrize(
    ("command", "image"),
    [
        (("npx", "playwright", "test"), "mcr.microsoft.com/playwright:v1.66.1-noble"),
        (("npm", "test"), "node:24"),
        (("pytest",), "python:3.13"),
    ],
)
def test_the_suggested_image_fits_the_tools_the_tests_use(
    command: tuple[str, ...], image: str
) -> None:
    """A browser, Node or Python image."""
    assert suggested_image((), (Runner("t/", ".", command),)) == image


@pytest.mark.spec063_AC10
def test_the_long_docker_hub_name_is_the_short_one() -> None:
    """Both ways of writing it ask the same registry."""
    assert parse_image("docker.io/library/python:3.13").registry == "registry-1.docker.io"


@pytest.mark.spec063_AC10
def test_a_registry_that_asks_to_sign_in_without_security_is_refused() -> None:
    """Nothing is sent to an address that is not https."""
    asked: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        """Ask for a token from a plain address."""
        asked.append(request.url.scheme)
        challenge = 'Bearer realm="http://auth.example/token"'
        return httpx.Response(401, headers={"www-authenticate": challenge})

    with pytest.raises(RegistryError):
        look_up(parse_image("python:3.13"), transport=httpx.MockTransport(answer))
    assert asked == ["https"]


@pytest.mark.spec063_AC13
@pytest.mark.parametrize(
    ("token", "created"),
    [({}, "2026-12-01T00:00:00Z"), ([], "2026-12-01T00:00:00Z")],
)
def test_a_strange_answer_from_a_registry_is_an_error_not_a_crash(
    token: object, created: str
) -> None:
    """The health check then says the age was not checked."""

    def answer(request: httpx.Request) -> httpx.Response:
        """Ask to sign in, then give a token answer of the wrong shape."""
        if request.url.host == "auth.example":
            return httpx.Response(200, json=token)
        challenge = 'Bearer realm="https://auth.example/token"'
        return httpx.Response(401, headers={"www-authenticate": challenge})

    with pytest.raises(RegistryError):
        look_up(parse_image("python:3.13"), transport=httpx.MockTransport(answer))


@pytest.mark.spec063_AC13
@pytest.mark.parametrize(
    ("created", "expected"),
    [("2026-12-01T00:00:00", datetime(2026, 12, 1, tzinfo=UTC)), ("1970-01-01T00:00:00Z", None)],
)
def test_a_date_that_means_nothing_or_lacks_a_zone_is_handled(
    created: str, expected: datetime | None
) -> None:
    """Some builds carry no real date."""
    transport, _ = _registry(created)

    assert look_up(parse_image("python:3.13"), transport=transport).created == expected


@pytest.mark.spec063_AC13
def test_the_default_image_of_a_project_with_no_tests_yet_is_checked(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A new project's image ages too."""
    path = repo / ".harness" / "project.toml"
    text = path.read_text(encoding="utf-8").replace(RUNNERS, "")
    path.write_text(text.replace("[tests]", f'[tests]\nimage = "python:3.13@{OLD}"'), "utf-8")
    monkeypatch.setattr("vidhi.adapters.registry.look_up", Registry(down=True))

    outcome = diagnose(repo, generic_dir=RULES, running_version=VERSION)

    assert "The age of the test image python:3.13 was not checked." in [
        line.text for line in outcome.lines
    ]


@pytest.mark.spec063_AC11
def test_the_move_command_shows_the_steps_for_the_test_image() -> None:
    """The release notes' upgrade steps are what an owner is shown when moving a project."""
    notes = Path(__file__).parents[1].joinpath("CHANGELOG.md").read_text(encoding="utf-8")

    shown = must_do(notes.split("### What changed")[1])

    assert shown.index("1. Run `harness-move`") < shown.index("2. Run `harness-init`")


@pytest.mark.spec064_AC9
def test_each_language_gets_an_image_that_can_run_it(repo: Path) -> None:
    """A Python and a TypeScript kind do not share one image."""
    path = repo / ".harness" / "project.toml"
    text = path.read_text(encoding="utf-8").replace(RUNNERS, "")
    path.write_text(
        text + '\n[[runners]]\nprefix = "tests/"\ncwd = "."\ncommand = ["python", "-m", "pytest"]\n'
        '\n[[runners]]\nprefix = "tests/"\ncwd = "."\nname = "TypeScript tests"\n'
        'command = ["npx", "vitest"]\n',
        encoding="utf-8",
    )

    _setup(repo, Script({}), "--stack", "python,typescript-react")

    settings = _settings(repo)
    assert settings["tests"] == {"image": f"python:3.13@{NEW}"}
    assert [r.get("image") for r in settings["runners"]] == [None, f"node:24@{NEW}"]  # type: ignore[union-attr]


@pytest.mark.spec064_AC9
def test_a_folder_shared_by_two_kinds_is_named_once(repo: Path) -> None:
    """The health check says each missing image once."""
    path = repo / ".harness" / "project.toml"
    text = path.read_text(encoding="utf-8").replace(RUNNERS, "")
    kind = '\n[[runners]]\nprefix = "tests/"\ncwd = "."\ncommand = ["pytest"]\n'
    path.write_text(text + kind + kind, encoding="utf-8")
    (repo / ".github" / "workflows").mkdir(parents=True, exist_ok=True)
    (repo / ".github" / "workflows" / "vidhi.yml").write_text(
        "uses: rsoman/vidhi-ai/.github/workflows/step.yml@v0.2.0\n", encoding="utf-8"
    )

    problems = missing_images(repo, load_project(repo))

    assert len(problems) == 1


@pytest.mark.spec065_AC8
def test_setup_writes_a_service_digest_beside_a_kind_with_no_service(repo: Path) -> None:
    """The second kind of test has the only service."""
    path = repo / ".harness" / "project.toml"
    path.write_text(
        path.read_text(encoding="utf-8")
        + '\n[[runners.services]]\nname = "db"\nimage = "postgres:16"\nready = ["x"]\n',
        encoding="utf-8",
    )

    _, out = _setup(repo, Script({"postgres:16 has no digest": "y"}))

    assert f'image = "postgres:16@{NEW}"' in path.read_text(encoding="utf-8"), out


def test_setup_offers_a_default_image_when_every_kind_has_its_own(repo: Path) -> None:
    """The team's commands need it, and the health check setup runs asks for it."""
    path = repo / ".harness" / "project.toml"
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    kept = "".join(line for line in lines if not line.startswith("image = "))
    path.write_text(
        kept.replace("\n[[runners]]\n", f'\n[[runners]]\nimage = "node:24@{NEW}"\n'), "utf-8"
    )
    script = Script({})

    code, out = _setup(repo, script)

    assert code == 0, out
    assert any(prompt.startswith("Test image (") for prompt in script.prompts)
    assert load_project(repo).test_image == f"python:3.13@{NEW}"


def test_setup_says_when_a_kind_of_test_has_another_image(repo: Path) -> None:
    """The team's commands do not run in that one."""
    _, out = _setup(repo, Script({}))

    assert IMAGE_NOTE in out
