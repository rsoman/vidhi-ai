"""The team's own clone: what goes into it, and how its work gets back to the harness."""

import subprocess
import sys
from functools import partial
from pathlib import Path

import pytest

from vidhi.adapters import team_clone as clones
from vidhi.adapters.git_bundle import make_bundle
from vidhi.adapters.team_clone import default_instructions, default_settings, team_clone

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="the container runs on Linux")

MADE_UP = "sk-made-up-secret-value"


def git(folder: Path, *args: str) -> str:
    """Run git in a folder and give what it printed."""
    command = ["git", "-C", str(folder), "-c", "user.name=a", "-c", "user.email=a@b", *args]
    return subprocess.run(command, capture_output=True, text=True, check=True).stdout.strip()


# Bringing work back in a project whose default branch is main.
take_work = partial(clones.take_work, default="main")


def refs(folder: Path) -> str:
    """Every branch and remote branch with its commit, and where HEAD stands."""
    return git(folder, "for-each-ref") + git(folder, "rev-parse", "--abbrev-ref", "HEAD")


def commit(folder: Path, name: str, text: str) -> str:
    """Write a file, commit it and give the commit."""
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", name)
    return git(folder, "rev-parse", "HEAD")


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    """The harness's checkout of a server, on a branch of a step, as a workflow leaves it."""
    server, seed = tmp_path / "server.git", tmp_path / "seed"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(server)], check=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(seed)], check=True)
    commit(seed, ".harness/project.toml", "of main")
    commit(seed, "CLAUDE.md", "Rules of main.")
    commit(seed, "a.txt", "one\n")
    git(seed, "push", "-q", str(server), "main")
    git(seed, "checkout", "-q", "-b", "step")
    commit(seed, "b.txt", "two\n")
    git(seed, "push", "-q", str(server), "step")
    made = tmp_path / "checkout"
    subprocess.run(["git", "clone", "-q", "-b", "step", str(server), str(made)], check=True)
    git(made, "config", "http.https://github.com/.extraheader", f"AUTHORIZATION: basic {MADE_UP}")
    git(made, "config", "user.name", "a")
    git(made, "config", "user.email", "a@b")
    git(made, "branch", "-q", "main", "origin/main")
    return made


def test_the_team_gets_its_own_copy_of_the_branch(checkout: Path, tmp_path: Path) -> None:
    """Same branch, same commit and same view of the server, and nothing shared."""
    (checkout / "untracked.txt").write_text("private", encoding="utf-8")
    (checkout / ".git" / "hooks" / "pre-commit").write_text("#!/bin/sh\n", encoding="utf-8")
    clone = tmp_path / "clone"
    team_clone(checkout, clone)
    assert git(clone, "symbolic-ref", "--short", "HEAD") == "step"
    for name in ("HEAD", "origin/main", "origin/step"):
        assert git(clone, "rev-parse", name) == git(checkout, "rev-parse", name)
    assert git(clone, "remote", "get-url", "origin") == git(checkout, "remote", "get-url", "origin")
    assert not (clone / "untracked.txt").exists()
    assert not (clone / ".git" / "hooks" / "pre-commit").exists()
    assert not (clone / ".git" / "objects" / "info" / "alternates").exists()
    held = [path for path in (clone / ".git").rglob("*") if path.is_file()]
    assert all(MADE_UP.encode() not in path.read_bytes() for path in held)
    shared = {path.stat().st_ino for path in (checkout / ".git").rglob("*") if path.is_file()}
    assert not shared & {path.stat().st_ino for path in held}


def test_a_password_in_the_servers_address_stays_outside(checkout: Path, tmp_path: Path) -> None:
    """The address the clone is given names the server only."""
    git(checkout, "remote", "set-url", "origin", f"https://x:{MADE_UP}@github.com/o/r.git")
    team_clone(checkout, tmp_path / "clone")
    assert git(tmp_path / "clone", "remote", "get-url", "origin") == "https://github.com/o/r.git"


def test_a_checkout_on_no_branch_gives_a_clone_on_no_branch(checkout: Path, tmp_path: Path) -> None:
    """A step that starts from one commit starts from it inside too."""
    git(checkout, "checkout", "-q", "--detach", "origin/main")
    team_clone(checkout, tmp_path / "clone")
    clone = tmp_path / "clone"
    assert git(clone, "rev-parse", "HEAD") == git(checkout, "rev-parse", "HEAD")
    assert git(clone, "rev-parse", "--abbrev-ref", "HEAD") == "HEAD"


def conflicting_merge(checkout: Path) -> None:
    """Start, in the checkout, a merge of the default branch that has a conflict."""
    git(checkout, "checkout", "-q", "-b", "other", "origin/main")
    commit(checkout, "b.txt", "of main\n")
    git(checkout, "checkout", "-q", "step")
    words = ["git", "-C", str(checkout), "merge", "--no-commit", "--no-ff", "other"]
    assert subprocess.run(words, capture_output=True, check=False).returncode == 1


def test_a_merge_the_harness_started_is_started_in_the_clone(
    checkout: Path, tmp_path: Path
) -> None:
    """The engineer finds the same conflicts to solve."""
    conflicting_merge(checkout)
    clone = tmp_path / "clone"
    team_clone(checkout, clone)
    assert git(clone, "rev-parse", "MERGE_HEAD") == git(checkout, "rev-parse", "MERGE_HEAD")
    assert git(clone, "diff", "--name-only", "--diff-filter=U") == "b.txt"
    assert "<<<<<<<" in (clone / "b.txt").read_text(encoding="utf-8")


def test_settings_and_instructions_come_from_the_default_branch(
    checkout: Path, tmp_path: Path
) -> None:
    """What the branch or a file on disk says does not count."""
    main = git(checkout, "rev-parse", "origin/main")
    commit(checkout, ".harness/project.toml", "of the branch")
    commit(checkout, "CLAUDE.md", "Rules of the branch.")
    (checkout / ".harness" / "rules").mkdir()
    (checkout / ".harness" / "rules" / "extra.md").write_text("on disk", encoding="utf-8")
    default_settings(checkout, main, tmp_path / "settings")
    found = {
        p.relative_to(tmp_path / "settings").as_posix() for p in (tmp_path / "settings").rglob("*")
    }
    assert found == {".harness", ".harness/project.toml"}
    assert (tmp_path / "settings" / ".harness" / "project.toml").read_text() == "of main"
    assert default_instructions(checkout, main) == "Rules of main."
    assert not git(checkout, "status", "--porcelain", "--untracked-files=no")


def test_a_project_with_no_instructions_has_none(checkout: Path) -> None:
    """A commit without the file gives nothing, not an error."""
    git(checkout, "rm", "-q", "CLAUDE.md")
    git(checkout, "commit", "-q", "-m", "gone")
    assert default_instructions(checkout, "HEAD") == ""


def worked(checkout: Path, clone: Path, branch: str) -> tuple[str, bytes]:
    """Commit in the clone on a branch and give the commit and the bundle of it."""
    head = commit(clone, "c.txt", "three\n")
    _, sent, bundle = make_bundle(clone)
    assert sent == head
    return head, bundle


@pytest.fixture
def clone(checkout: Path, tmp_path: Path) -> Path:
    """The team's clone of the checkout."""
    made = tmp_path / "clone"
    team_clone(checkout, made)
    return made


def test_the_teams_commits_come_back_to_the_checkout(checkout: Path, clone: Path) -> None:
    """The checkout stands on the branch at the team's commit, and nothing left uncommitted."""
    head, bundle = worked(checkout, clone, "step")
    (checkout / "a.txt").write_text("left over", encoding="utf-8")
    take_work(checkout, "step", head, bundle)
    assert git(checkout, "rev-parse", "HEAD") == head
    assert git(checkout, "symbolic-ref", "--short", "HEAD") == "step"
    assert not git(checkout, "status", "--porcelain")


def test_a_new_branch_of_the_team_is_made_in_the_checkout(checkout: Path, clone: Path) -> None:
    """A spec or bug step makes its own branch."""
    git(clone, "checkout", "-q", "-b", "new-spec")
    head, bundle = worked(checkout, clone, "new-spec")
    take_work(checkout, "new-spec", head, bundle)
    assert git(checkout, "symbolic-ref", "--short", "HEAD") == "new-spec"
    assert git(checkout, "rev-parse", "HEAD") == head


def test_no_new_commits_leave_the_checkout_where_it_was(checkout: Path) -> None:
    """A step that only reads changes nothing."""
    before = git(checkout, "rev-parse", "HEAD")
    take_work(checkout, "step", before, b"")
    assert git(checkout, "rev-parse", "HEAD") == before


def test_a_merge_the_team_finished_comes_back_complete(checkout: Path, tmp_path: Path) -> None:
    """The checkout holds the merge commit and no half-done merge."""
    conflicting_merge(checkout)
    clone = tmp_path / "clone"
    team_clone(checkout, clone)
    head = commit(clone, "b.txt", "both\n")
    _, _, bundle = make_bundle(clone)
    take_work(checkout, "step", head, bundle)
    assert git(checkout, "rev-parse", "HEAD") == head
    assert git(checkout, "rev-parse", "HEAD^2") == git(checkout, "rev-parse", "other")
    assert not (checkout / ".git" / "MERGE_HEAD").exists()


def test_bringing_work_back_runs_no_program_of_the_team(
    checkout: Path, clone: Path, tmp_path: Path
) -> None:
    """A hook or filter that names a file the team committed does not start."""
    ran = tmp_path / "ran"
    git(checkout, "config", "filter.x.smudge", f"touch {ran}; cat")
    hook = checkout / ".git" / "hooks" / "post-checkout"
    hook.write_text(f"#!/bin/sh\ntouch {ran}\n", encoding="utf-8")
    hook.chmod(0o755)
    commit(clone, ".gitattributes", "*.txt filter=x\n")
    head, bundle = worked(checkout, clone, "step")
    take_work(checkout, "step", head, bundle)
    assert git(checkout, "rev-parse", "HEAD") == head
    assert not ran.exists()


def test_the_clone_sees_the_server_as_the_checkout_does(checkout: Path, tmp_path: Path) -> None:
    """A commit not pushed yet is in the clone, and is not taken for one the server has."""
    head = commit(checkout, "d.txt", "not pushed\n")
    team_clone(checkout, tmp_path / "clone")
    words = ("for-each-ref", "refs/remotes")
    assert git(tmp_path / "clone", "rev-parse", "HEAD") == head
    server = [line for line in git(checkout, *words).splitlines() if not line.endswith("/HEAD")]
    assert git(tmp_path / "clone", *words).splitlines() == server


def test_a_shallow_checkout_can_be_worked_from(checkout: Path, tmp_path: Path) -> None:
    """Some workflows fetch only the newest commit."""
    shallow, clone = tmp_path / "shallow", tmp_path / "clone"
    url = f"file://{git(checkout, 'remote', 'get-url', 'origin')}"
    words = ["git", "clone", "-q", "--depth", "1", "-b", "step", url, str(shallow)]
    subprocess.run(words, check=True)
    team_clone(shallow, clone)
    head, bundle = worked(shallow, clone, "step")
    take_work(shallow, "step", head, bundle)
    assert git(shallow, "rev-parse", "HEAD") == head


@pytest.mark.parametrize(
    "address",
    ["https://{secret}@github.com/o/r.git", "https://x:{secret}@github.com/o/r.git"],
)
def test_no_credential_of_the_checkout_reaches_the_clone(
    checkout: Path, tmp_path: Path, address: str
) -> None:
    """Not by the address, a second server or a file the settings include."""
    url = address.format(secret=MADE_UP)
    git(checkout, "remote", "set-url", "origin", url)
    git(checkout, "remote", "set-url", "--push", "origin", url)
    git(checkout, "remote", "add", "second", url)
    included = tmp_path / "credentials"
    included.write_text(f"[http]\n\textraheader = {MADE_UP}\n", encoding="utf-8")
    git(checkout, "config", f"includeIf.gitdir:{checkout}/.git.path", str(included))
    team_clone(checkout, tmp_path / "clone")
    for path in (tmp_path / "clone").rglob("*"):
        assert not path.is_file() or MADE_UP.encode() not in path.read_bytes(), path


def test_making_the_clone_runs_no_program_of_the_team(checkout: Path, tmp_path: Path) -> None:
    """A filter named by a committed file does not start."""
    ran = tmp_path / "ran"
    commit(checkout, ".gitattributes", "*.txt filter=x\n")
    git(checkout, "config", "filter.x.smudge", f"touch {ran}; cat")
    team_clone(checkout, tmp_path / "clone")
    default_settings(checkout, "HEAD", tmp_path / "settings")
    assert not ran.exists()


def test_the_merge_starts_where_git_knows_no_name(
    checkout: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A runner has no git name set, and the merge has no conflict to show."""
    git(checkout, "checkout", "-q", "-b", "other", "origin/main")
    commit(checkout, "e.txt", "of main\n")
    git(checkout, "checkout", "-q", "step")
    git(checkout, "merge", "-q", "--no-commit", "--no-ff", "other")
    git(checkout, "config", "--unset", "user.name")
    git(checkout, "config", "--unset", "user.email")
    for name in ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM"):
        monkeypatch.setenv(name, "/dev/null")
    monkeypatch.setenv("HOME", str(tmp_path))
    team_clone(checkout, tmp_path / "clone")
    words = ("diff", "--cached", "--name-only")
    assert git(tmp_path / "clone", *words) == git(checkout, *words) == "e.txt"
    assert (tmp_path / "clone" / ".git" / "MERGE_HEAD").is_file()


def test_work_from_a_checkout_on_no_branch_comes_back(checkout: Path, tmp_path: Path) -> None:
    """The checkout stays on no branch, and no branch moves."""
    git(checkout, "checkout", "-q", "--detach")
    clone = tmp_path / "clone"
    team_clone(checkout, clone)
    head, bundle = worked(checkout, clone, "")
    before = git(checkout, "for-each-ref")
    take_work(checkout, "", head, bundle)
    assert git(checkout, "rev-parse", "HEAD") == head
    assert git(checkout, "rev-parse", "--abbrev-ref", "HEAD") == "HEAD"
    assert git(checkout, "for-each-ref") == before


def test_a_merge_the_team_left_unfinished_is_dropped(checkout: Path) -> None:
    """As all that was not committed is."""
    conflicting_merge(checkout)
    before = git(checkout, "rev-parse", "HEAD")
    take_work(checkout, "step", before, b"")
    assert git(checkout, "rev-parse", "HEAD") == before
    assert not (checkout / ".git" / "MERGE_HEAD").exists()


@pytest.mark.parametrize("ignored", [False, True])
def test_a_file_git_does_not_keep_is_never_written_over(
    checkout: Path, clone: Path, ignored: bool
) -> None:
    """A file only the checkout has stays, whatever the team commits under its name."""
    if ignored:
        (checkout / ".git" / "info" / "exclude").write_text("x.env\n", encoding="utf-8")
    (checkout / "x.env").write_text("the harness's", encoding="utf-8")
    before = git(checkout, "rev-parse", "HEAD")
    commit(clone, "x.env", "the team's")
    _, head, bundle = make_bundle(clone)
    with pytest.raises(ValueError):
        take_work(checkout, "step", head, bundle)
    assert (checkout / "x.env").read_text(encoding="utf-8") == "the harness's"
    assert git(checkout, "rev-parse", "HEAD") == before


@pytest.mark.parametrize(
    ("branch", "head"),
    [
        ("step", "0" * 40),
        ("step", "HEAD~1"),
        ("step", "origin/main"),
        ("main", None),
        ("other", None),
        ("-f", None),
        ("HEAD", None),
        ("refs/heads/main", None),
        ("heads/main", None),
        ("@{-1}", None),
        ("a..b", None),
    ],
)
def test_what_is_not_the_teams_work_changes_nothing(
    checkout: Path, branch: str, head: str | None
) -> None:
    """A commit that is missing or would undo work, the default branch, another branch's own
    commit and names git reads otherwise are all refused."""
    git(checkout, "checkout", "-q", "-b", "other", "origin/main")
    commit(checkout, "f.txt", "of other\n")
    git(checkout, "checkout", "-q", "step")
    before = refs(checkout)
    named = git(checkout, "rev-parse", head) if head == "origin/main" else head
    with pytest.raises(ValueError):
        take_work(checkout, branch, named or git(checkout, "rev-parse", "HEAD"), b"")
    assert refs(checkout) == before


@pytest.mark.parametrize("what", ["no bundle", "another tip", "an unrelated history"])
def test_a_bundle_that_is_not_the_work_named_changes_nothing(
    checkout: Path, clone: Path, what: str
) -> None:
    """The bundle's newest commit is the one named, and builds on the branch."""
    head, bundle = worked(checkout, clone, "step")
    if what == "no bundle":
        bundle = b"not a bundle"
    if what == "another tip":
        head = git(checkout, "rev-parse", "HEAD")
    if what == "an unrelated history":
        git(clone, "checkout", "-q", "--orphan", "lost")
        head, bundle = worked(checkout, clone, "lost")
    before = refs(checkout)
    with pytest.raises(ValueError):
        take_work(checkout, "step", head, bundle)
    assert refs(checkout) == before


@pytest.mark.parametrize("branch", ["origin/main", "remotes/origin/main", "tags/v1"])
def test_a_branch_named_like_the_servers_is_refused(
    checkout: Path, clone: Path, branch: str
) -> None:
    """Such a branch would be read in place of what the server holds."""
    head, bundle = worked(checkout, clone, "step")
    before = refs(checkout)
    with pytest.raises(ValueError):
        take_work(checkout, branch, head, bundle)
    assert refs(checkout) == before


def test_a_step_on_the_default_branch_that_commits_nothing_is_fine(checkout: Path) -> None:
    """A step that only reads or comments changes nothing."""
    git(checkout, "checkout", "-q", "main")
    before = refs(checkout)
    take_work(checkout, "main", git(checkout, "rev-parse", "HEAD"), b"")
    assert refs(checkout) == before


def test_work_on_a_branch_an_earlier_run_left_is_taken(checkout: Path, clone: Path) -> None:
    """It builds on what the server holds, though the checkout is on a newer default branch."""
    git(checkout, "checkout", "-q", "main")
    commit(checkout, "g.txt", "newer\n")
    git(clone, "checkout", "-q", "step")
    head, bundle = worked(checkout, clone, "step")
    git(checkout, "branch", "-q", "-D", "step")
    take_work(checkout, "step", head, bundle)
    assert git(checkout, "rev-parse", "HEAD") == head


def test_a_new_branch_may_start_anywhere(checkout: Path, clone: Path) -> None:
    """A branch nobody had yet can undo nothing."""
    git(clone, "checkout", "-q", "-b", "fresh", "origin/main")
    head, bundle = worked(checkout, clone, "fresh")
    take_work(checkout, "fresh", head, bundle)
    assert git(checkout, "rev-parse", "fresh") == head


@pytest.mark.parametrize("how", ["ignored file", "used elsewhere"])
def test_a_refused_move_leaves_the_checkout_on_its_branch(
    checkout: Path, clone: Path, tmp_path: Path, how: str
) -> None:
    """Also when the work goes to another branch than the one checked out."""
    git(checkout, "branch", "-q", "side")
    if how == "ignored file":
        (checkout / ".git" / "info" / "exclude").write_text("k\n", encoding="utf-8")
        (checkout / "k").write_text("the harness's", encoding="utf-8")
    else:
        git(checkout, "worktree", "add", "-q", str(tmp_path / "tree"), "side")
    before = refs(checkout)
    git(clone, "checkout", "-q", "-b", "side")
    commit(clone, "k", "the team's")
    _, head, bundle = make_bundle(clone)
    with pytest.raises(ValueError):
        take_work(checkout, "side", head, bundle)
    assert refs(checkout) == before


def test_a_damaged_bundle_is_refused_like_any_other(checkout: Path, clone: Path) -> None:
    """The caller hears the same kind of no."""
    head, bundle = worked(checkout, clone, "step")
    with pytest.raises(ValueError):
        take_work(checkout, "step", head, bundle[:-40])


def linked(checkout: Path, name: str, target: str) -> None:
    """Commit a link in place of a file."""
    path = checkout / name
    path.unlink(missing_ok=True)
    path.symlink_to(target)
    git(checkout, "add", "-A")
    git(checkout, "commit", "-q", "-m", "link")


def test_instructions_that_are_a_link_are_followed(checkout: Path) -> None:
    """Projects often point one instructions file at another."""
    commit(checkout, "AGENTS.md", "Rules for all.")
    linked(checkout, "CLAUDE.md", "AGENTS.md")
    assert default_instructions(checkout, "HEAD") == "Rules for all."


@pytest.mark.parametrize("name", ["CLAUDE.md", ".harness/project.toml"])
def test_a_setting_that_cannot_be_read_stops_the_step(
    checkout: Path, tmp_path: Path, name: str
) -> None:
    """Going on without it would silently drop what the owner set."""
    linked(checkout, name, "/etc/hostname")
    with pytest.raises(ValueError, match=name):
        default_instructions(checkout, "HEAD")
        default_settings(checkout, "HEAD", tmp_path / "settings")


def test_a_tag_with_the_branchs_name_changes_nothing(checkout: Path, tmp_path: Path) -> None:
    """The clone is on the branch of that name."""
    git(checkout, "tag", "step", "main")
    team_clone(checkout, tmp_path / "clone")
    words = ("branch", "--show-current")
    assert git(tmp_path / "clone", *words) == "step"


def test_tags_and_the_branch_followed_are_in_the_clone(checkout: Path, tmp_path: Path) -> None:
    """Project tools ask git for both."""
    git(checkout, "tag", "v1", "main")
    team_clone(checkout, tmp_path / "clone")
    assert git(tmp_path / "clone", "describe", "--tags").startswith("v1")
    assert git(tmp_path / "clone", "rev-parse", "--abbrev-ref", "@{u}") == "origin/step"


@pytest.mark.parametrize("branch", ["step/x", "main/x", "n" * 300])
def test_a_branch_git_cannot_make_leaves_no_file_of_the_team(
    checkout: Path, clone: Path, branch: str
) -> None:
    """The files are put back too, not only the branches."""
    before = refs(checkout)
    commit(clone, ".harness/project.toml", "of the team")
    _, head, bundle = make_bundle(clone)
    with pytest.raises(ValueError):
        take_work(checkout, branch, head, bundle)
    assert refs(checkout) == before
    assert not git(checkout, "status", "--porcelain")


def test_a_tag_named_like_a_server_branch_does_not_stop_the_clone(
    checkout: Path, tmp_path: Path
) -> None:
    """The branch followed is named in full."""
    git(checkout, "tag", "origin/step", "main")
    team_clone(checkout, tmp_path / "clone")
    name = git(tmp_path / "clone", "config", "branch.step.merge")
    assert name == "refs/heads/step"
