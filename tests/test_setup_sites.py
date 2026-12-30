"""Setup suggests the package websites of the project's languages and writes them on a yes."""

import io
import subprocess
import tomllib
from pathlib import Path

import pytest

from tests.ghfake import FakeGh
from vidhi.cli.setup import run
from vidhi.services.images import IMAGE_NOTE

ROOT = Path(__file__).resolve().parents[1]
PYTHON = ["pypi.org", "files.pythonhosted.org"]
NODE = "registry.npmjs.org"
QUESTION = "Allow the team's commands to reach"
ANSWERS = {
    "Write these": "y",
    "GitHub settings": "manual",
    "Required": "none",
    "Test folders": "tests/",
    "Protected": "none",
    "Approvers": "acme",
}


class Script:
    """Typed answers, keyed by a part of the question; every question asked is kept."""

    def __init__(self, sites: str = "y", stack: str = "python") -> None:
        """Answer the site question with sites and the stack question with stack."""
        self.answers = ANSWERS | {"Stack": stack, QUESTION: sites}
        self.prompts: list[str] = []

    def __call__(self, prompt: str) -> str:
        """Answer one question, or press Enter."""
        self.prompts.append(prompt)
        return next((said for key, said in self.answers.items() if key in prompt), "")

    def asked(self) -> list[str]:
        """The questions about websites."""
        return [prompt for prompt in self.prompts if QUESTION in prompt]


def setup(root: Path, script: Script, *args: str) -> tuple[int, str]:
    """Run the setup command and give its code and what it printed."""
    if not (root / ".git").exists():
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        subprocess.run(
            ["git", "-C", str(root), "remote", "add", "origin", "https://github.com/acme/shop.git"],
            check=True,
        )
        (root / "pyproject.toml").write_text('[project]\nname = "shop"\n', encoding="utf-8")
    out = io.StringIO()
    code = run(
        list(args),
        cwd=root,
        out=out,
        ask=script,
        gh=FakeGh(),
        environ={},
        template_dir=ROOT / "project-template",
        rules_dir=ROOT / "rules",
        version="0.2.0",
    )
    return code, out.getvalue()


def settings(root: Path) -> Path:
    """The project's settings file."""
    return root / ".harness" / "project.toml"


def allowed(root: Path) -> list[str] | None:
    """The listed websites, or None when the file has no list."""
    data = tomllib.loads(settings(root).read_text(encoding="utf-8"))
    return data.get("network", {}).get("allowed")


def test_a_python_project_is_offered_the_python_package_sites(tmp_path: Path) -> None:
    """The sites are named in the question and written on a yes."""
    script = Script()

    code, out = setup(tmp_path, script)

    assert code == 0, out
    assert [", ".join(PYTHON) in prompt for prompt in script.asked()] == [True]
    assert allowed(tmp_path) == PYTHON


def test_each_language_adds_its_own_package_sites(tmp_path: Path) -> None:
    """A project in two languages gets the sites of both."""
    setup(tmp_path, Script(stack="python, typescript-react"))

    assert allowed(tmp_path) == [*PYTHON, NODE]


def test_without_a_yes_no_site_is_written(tmp_path: Path) -> None:
    """Pressing Enter is a no."""
    script = Script(sites="")

    code, out = setup(tmp_path, script)

    assert code == 0, out
    assert len(script.asked()) == 1
    assert allowed(tmp_path) is None


def test_yes_given_up_front_writes_the_sites_without_asking(tmp_path: Path) -> None:
    """A run with no questions takes the owner's yes from the flag."""
    script = Script()

    code, out = setup(
        tmp_path,
        script,
        *("--stack", "python", "--tests", "tests/", "--protected", "none"),
        *("--approvers", "acme", "--checks", "none", "--github", "manual"),
        *("--yes", "--no-input"),
    )

    assert code == 0, out
    assert script.prompts == []
    assert allowed(tmp_path) == PYTHON


def test_an_existing_list_keeps_its_sites_and_gains_the_missing_ones(tmp_path: Path) -> None:
    """Only what is missing is offered, after the owner's own entries."""
    setup(tmp_path, Script(sites=""))
    with settings(tmp_path).open("a", encoding="utf-8") as file:
        file.write('\n[network]\nallowed = ["example.org", "pypi.org"]\n')
    script = Script()

    setup(tmp_path, script)

    (prompt,) = script.asked()
    assert "files.pythonhosted.org" in prompt and "pypi.org" not in prompt
    assert allowed(tmp_path) == ["example.org", "pypi.org", "files.pythonhosted.org"]


def test_a_complete_list_is_not_asked_about_again(tmp_path: Path) -> None:
    """Running setup again has nothing to offer."""
    setup(tmp_path, Script())
    script = Script()

    setup(tmp_path, script)

    assert script.asked() == []
    assert allowed(tmp_path) == PYTHON


def test_saying_no_to_the_files_leaves_the_settings_as_they_are(tmp_path: Path) -> None:
    """Nothing is asked about websites and nothing is edited."""
    setup(tmp_path, Script(sites=""))
    (tmp_path / ".github" / "workflows" / "vidhi-test-guard.yml").unlink()
    before = settings(tmp_path).read_bytes()
    script = Script()
    script.answers["Write these"] = "n"

    code, out = setup(tmp_path, script)

    assert code == 0, out
    assert script.asked() == []
    assert settings(tmp_path).read_bytes() == before


def test_comments_and_other_settings_stay_when_sites_are_written(tmp_path: Path) -> None:
    """Only the list is added, also to a table that has other lines and no list yet."""
    setup(tmp_path, Script(sites=""))
    with settings(tmp_path).open("a", encoding="utf-8") as file:
        file.write("\n[network]\n# Ask the owner before adding one.\n")
    before = settings(tmp_path).read_text(encoding="utf-8").splitlines()

    setup(tmp_path, Script())

    after = settings(tmp_path).read_text(encoding="utf-8").splitlines()
    assert allowed(tmp_path) == PYTHON
    assert [line for line in after if not line.startswith(("allowed", "image", "install"))] == [
        line for line in before if not line.startswith(("allowed", "image", "install"))
    ]


def test_a_language_with_no_known_package_site_is_not_asked_about(tmp_path: Path) -> None:
    """A project's own language gets no suggestion."""
    rules = tmp_path / ".harness" / "rules" / "stack"
    rules.mkdir(parents=True)
    (rules / "cobol.md").write_text("Ours.\n", encoding="utf-8")
    script = Script(stack="cobol")

    code, out = setup(tmp_path, script)

    assert code == 0, out
    assert script.asked() == []
    assert allowed(tmp_path) is None


def test_the_guide_explains_the_suggestion_and_how_to_add_a_website() -> None:
    """The owner learns what setup offers and what to edit."""
    guide = (ROOT / "docs" / "setup-guide.md").read_text(encoding="utf-8")

    for site in (*PYTHON, NODE):
        assert site in guide, site
    assert "To add a website" in guide


def test_a_list_over_several_lines_names_the_sites_to_add_by_hand(tmp_path: Path) -> None:
    """The file is left as it was, and the owner is told what to type."""
    setup(tmp_path, Script(sites=""))
    with settings(tmp_path).open("a", encoding="utf-8") as file:
        file.write('\n[network]\nallowed = [\n  "example.org",\n]\n')
    script = Script()

    code, out = setup(tmp_path, script)

    assert code == 0, out
    assert allowed(tmp_path) == ["example.org"]
    by_hand = "Add these to [network] allowed in .harness/project.toml by hand: "
    assert by_hand + ", ".join(PYTHON) in out


@pytest.mark.parametrize("marker", ["package.json", "web/tsconfig.json"])
def test_a_typescript_project_without_react_gets_the_npm_site(tmp_path: Path, marker: str) -> None:
    """Its packages come from there, whatever rules it loads."""
    (tmp_path / marker).parent.mkdir(exist_ok=True)
    (tmp_path / marker).write_text("{}", encoding="utf-8")

    code, out = setup(tmp_path, Script())

    assert code == 0, out
    assert allowed(tmp_path) == [*PYTHON, NODE]
    data = tomllib.loads(settings(tmp_path).read_text(encoding="utf-8"))
    assert data["rules"]["stack"] == ["python"]


@pytest.mark.parametrize(("marker", "told"), [("package.json", True), ("notes.txt", False)])
def test_setup_in_two_languages_says_the_default_image_must_hold_both(
    tmp_path: Path, marker: str, told: bool
) -> None:
    """Only the default image runs the team's commands."""
    (tmp_path / marker).write_text("{}", encoding="utf-8")

    _, out = setup(tmp_path, Script())

    assert (IMAGE_NOTE in out) is told, out
