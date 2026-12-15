"""Secret values: the PR scan and masking of everything the harness posts (spec 001 AC27, AC28).

Sample secrets are built at run time from pieces, so this file holds no value that looks like a
real secret and the scanners that watch this repository stay quiet.
"""

from pathlib import Path

import httpx
import pytest

from tests.conftest import git
from vidhi.adapters.github_rest import GitHubClient
from vidhi.core.secret_scan import mask
from vidhi.services.secret_scan import scan_added_lines

GITHUB_TOKEN = "ghp" + "_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
ANTHROPIC_KEY = "sk-" + "ant-" + "api03-" + "x" * 40
AWS_KEY = "AKIA" + "ABCDEFGHIJKLMNOP"
PRIVATE_KEY = "-----BEGIN " + "RSA PRIVATE KEY-----\nMIIEow\n-----END " + "RSA PRIVATE KEY-----"


def _commit(repo: Path, message: str) -> str:
    """Commit every change in repo and return the new commit id."""
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


@pytest.mark.spec001_AC28
@pytest.mark.parametrize("secret", [GITHUB_TOKEN, ANTHROPIC_KEY, AWS_KEY, PRIVATE_KEY])
def test_mask_hides_a_secret_and_keeps_the_rest(secret: str) -> None:
    masked = mask(f"before {secret} after")
    assert secret not in masked
    assert masked.startswith("before ")
    assert masked.endswith(" after")
    assert "[masked]" in masked


@pytest.mark.spec001_AC28
def test_mask_leaves_ordinary_text_alone() -> None:
    text = "Run record: `review` round 1 by lead-engineer, ok. sha 1a2b3c4d5e6f"
    assert mask(text) == text


@pytest.mark.spec001_AC28
def test_every_comment_the_client_posts_is_masked() -> None:
    sent: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request.content.decode())
        return httpx.Response(201, json={"id": 1})

    client = GitHubClient(token="t", repository="o/r", transport=httpx.MockTransport(handler))
    client.create_comment(1, f"leaked {GITHUB_TOKEN}")
    client.update_comment(1, f"leaked {ANTHROPIC_KEY}")
    assert all(GITHUB_TOKEN not in body and ANTHROPIC_KEY not in body for body in sent)
    assert all("[masked]" in body for body in sent)


@pytest.mark.spec001_AC27
def test_scan_names_file_and_line_of_an_added_secret_without_the_value(git_repo: Path) -> None:
    (git_repo / "app.py").write_text("x = 1\n", encoding="utf-8")
    base = _commit(git_repo, "base")
    (git_repo / "app.py").write_text(f"x = 1\ntoken = '{GITHUB_TOKEN}'\n", encoding="utf-8")
    head = _commit(git_repo, "Implement AC1")
    found = scan_added_lines(git_repo, base=base, head=head)
    assert [(f.file, f.line) for f in found] == [("app.py", 2)]
    assert GITHUB_TOKEN not in str(found)


@pytest.mark.spec001_AC27
def test_scan_finds_a_private_key_block(git_repo: Path) -> None:
    base = _commit(git_repo, "base")
    (git_repo / "id_rsa.txt").write_text(PRIVATE_KEY + "\n", encoding="utf-8")
    head = _commit(git_repo, "Implement AC1")
    assert [(f.file, f.line) for f in scan_added_lines(git_repo, base=base, head=head)] == [
        ("id_rsa.txt", 1)
    ]


@pytest.mark.spec001_AC27
def test_scan_ignores_removed_lines_and_clean_changes(git_repo: Path) -> None:
    (git_repo / "app.py").write_text(f"token = '{GITHUB_TOKEN}'\n", encoding="utf-8")
    base = _commit(git_repo, "base")
    (git_repo / "app.py").write_text("token = read_from_env()\n", encoding="utf-8")
    head = _commit(git_repo, "Remove the token")
    assert scan_added_lines(git_repo, base=base, head=head) == []


@pytest.mark.spec001_AC27
def test_scan_refuses_an_option_looking_base(git_repo: Path) -> None:
    _commit(git_repo, "base")
    with pytest.raises(ValueError, match="not a commit"):
        scan_added_lines(git_repo, base="--output=x", head="HEAD")


@pytest.mark.spec001_AC27
def test_scan_command_fails_and_prints_only_file_and_line(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from vidhi.services import secret_scan as secretscan

    base = _commit(git_repo, "base")
    (git_repo / "app.py").write_text(f"token = '{GITHUB_TOKEN}'\n", encoding="utf-8")
    _commit(git_repo, "Implement AC1")
    monkeypatch.chdir(git_repo)
    monkeypatch.setattr("sys.argv", ["harness-secret-scan", "--base", base])
    with pytest.raises(SystemExit) as stop:
        secretscan.main()
    assert stop.value.code == 1
    out = capsys.readouterr()
    assert "app.py:1" in out.out + out.err
    assert GITHUB_TOKEN not in out.out + out.err
