"""The secret search through every commit that would be published, on real Git repositories."""

import subprocess
from pathlib import Path

import pytest

from vidhi.core.starting_point import Start, starting_point
from vidhi.services.history_search import new_folder_tree, search_history, search_new_folder

# Built from parts, so this file itself holds nothing that looks like a key.
KEY = "AKIA" + "ABCDEFGHIJKLMNOP"


def git(root: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return done.stdout


def commit(root: Path, name: str, text: str, message: str = "change") -> None:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, "utf-8")
    git(root, "add", "-A", "-f")
    git(root, "commit", "-q", "-m", message)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    git(tmp_path, "init", "-q", "-b", "main")
    commit(tmp_path, "app.py", "x = 1\n")
    return tmp_path


@pytest.mark.spec078_AC2
def test_a_key_added_and_later_deleted_is_still_found(repo: Path) -> None:
    commit(repo, "settings.py", f"a = 1\nb = '{KEY}'\n")
    commit(repo, "settings.py", "a = 1\n")
    (found,) = search_history(repo)
    assert (found.file, found.line, found.kind) == ("settings.py", 2, "AWS access key")
    assert KEY not in repr(found)


@pytest.mark.spec078_AC2
def test_commit_messages_merges_and_secret_files_are_searched(repo: Path) -> None:
    commit(repo, "a.py", "a\n", message=f"remove {KEY}")
    git(repo, "checkout", "-q", "-b", "side")
    commit(repo, "b.py", "b\n")
    git(repo, "checkout", "-q", "main")
    git(repo, "merge", "-q", "--no-ff", "--no-commit", "side")
    (repo / "c.py").write_text(f"'{KEY}'\n", "utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "merge")
    commit(repo, "conf/.env", "A=1\n")
    found = {(f.file, f.kind) for f in search_history(repo)}
    assert ("commit message", "AWS access key") in found
    assert ("c.py", "AWS access key") in found
    assert ("conf/.env", "file that usually holds secrets") in found


@pytest.mark.spec078_AC2
def test_a_folder_without_commits_is_searched_without_ignored_files(tmp_path: Path) -> None:
    git(tmp_path, "init", "-q")
    (tmp_path / ".gitignore").write_text("ignored/\n", "utf-8")
    (tmp_path / "ignored").mkdir()
    (tmp_path / "ignored" / "x.py").write_text(f"'{KEY}'\n", "utf-8")
    (tmp_path / ".env").write_text("A=1\n", "utf-8")
    assert [f.file for f in search_new_folder(tmp_path, new_folder_tree(tmp_path))] == [".env"]
    assert git(tmp_path, "status", "--porcelain").count("??") >= 2  # nothing was staged


@pytest.mark.spec078_AC1
@pytest.mark.spec078_AC7
def test_the_starting_point_is_told_from_plain_facts() -> None:
    assert starting_point("", empty=True, commits=False) is Start.EMPTY
    assert starting_point("", empty=False, commits=False) is Start.NOT_ON_GITHUB
    assert starting_point("", empty=False, commits=True) is Start.NOT_ON_GITHUB
    on = "https://github.com/a/b.git"
    assert starting_point(on, empty=False, commits=True) is Start.ON_GITHUB
    assert starting_point("git@gitlab.com:a/b.git", empty=False, commits=True) is Start.OTHER_HOST


@pytest.mark.spec078_AC2
@pytest.mark.parametrize("setting", ["off", "cc", "combined"])
def test_the_search_does_not_depend_on_the_owners_git_settings(repo: Path, setting: str) -> None:
    git(repo, "checkout", "-q", "-b", "side")
    commit(repo, "b.py", "b\n")
    git(repo, "checkout", "-q", "main")
    git(repo, "merge", "-q", "--no-ff", "--no-commit", "side")
    (repo / "c.py").write_text(f"'{KEY}'\n", "utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "merge")
    git(repo, "config", "log.diffMerges", setting)
    assert "c.py" in {f.file for f in search_history(repo)}


@pytest.mark.spec078_AC2
def test_odd_names_other_encodings_and_more_secret_files_are_found(repo: Path) -> None:
    (repo / "wide.txt").write_bytes(f"{KEY}\n".encode("utf-16"))
    for name in ('q"x.pem', "prod.env", ".ENV", "id_ecdsa"):
        (repo / name).write_text("x\n", "utf-8")
    git(repo, "add", "-A", "-f")
    git(repo, "commit", "-q", "-m", "c")
    found = {f.file for f in search_history(repo)}
    assert {"wide.txt", 'q"x.pem', "prod.env", ".ENV", "id_ecdsa"} <= found


@pytest.mark.spec078_AC9
def test_tag_messages_are_searched_before_going_public(repo: Path) -> None:
    git(repo, "tag", "-a", "v1", "-m", f"key {KEY}")
    assert search_history(repo, "--all")
