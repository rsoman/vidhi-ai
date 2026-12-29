"""Makes the team its own clone of the harness's checkout, and brings its commits back."""

import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from vidhi.adapters.git import NO_HOOKS, run_git
from vidhi.adapters.git_bundle import SETTINGS_FOLDER, quiet_git, take_bundle
from vidhi.core.box_commands import BRANCH, COMMIT

INSTRUCTIONS = "CLAUDE.md"
# How git marks an ordinary file and one that can be run. Links and other kinds are left out.
FILES = ("100644", "100755")
# git wants a name to start a merge, though nothing is committed by it.
MERGE_NAME = {
    "GIT_COMMITTER_NAME": "vidhi",
    "GIT_COMMITTER_EMAIL": "vidhi@users.noreply.github.com",
}


def team_clone(checkout: Path, folder: Path) -> None:
    """A clone that shares nothing with the checkout: same commit, same view of the server, and
    a merge the harness started. No setting, hook or credential of the checkout goes along."""
    folder.mkdir(parents=True, exist_ok=True)
    run_git(folder, "init", "-q")
    run_git(folder, "remote", "add", "origin", _address(checkout))
    env = quiet_git(checkout, {})
    fetch = (*NO_HOOKS, "fetch", "-q", "--no-tags", "--update-shallow", str(checkout.resolve()))
    refs = "+refs/remotes/origin/*:refs/remotes/origin/*"
    run_git(folder, *fetch, "HEAD", refs, "^refs/remotes/origin/HEAD", added_env=env)
    head = run_git(checkout, "rev-parse", "HEAD").strip()
    branch = _branch(checkout)
    where = ("-B", branch) if branch else ("--detach",)
    run_git(folder, *NO_HOOKS, "checkout", "-q", *where, head, added_env=env)
    merging = checkout / run_git(checkout, "rev-parse", "--git-path", "MERGE_HEAD").strip()
    if merging.is_file():
        other = merging.read_text(encoding="ascii").split()[0]
        run_git(folder, *fetch, other, added_env=env)
        _merge(folder, other, {**env, **MERGE_NAME})


def default_settings(checkout: Path, commit: str, folder: Path) -> None:
    """Write the harness settings of one commit into a folder, leaving the checkout as it is."""
    folder.mkdir(parents=True, exist_ok=True)
    listed = run_git(checkout, "ls-tree", "-r", "-z", commit, "--", SETTINGS_FOLDER)
    for entry in filter(None, listed.split("\0")):
        about, name = entry.split("\t", 1)
        mode, _, blob = about.split()
        if mode not in FILES:
            continue
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        text = run_git(checkout, "cat-file", "blob", blob)
        target.write_bytes(text.encode("utf-8", errors="surrogateescape"))


def default_instructions(checkout: Path, commit: str) -> str:
    """The instructions for Claude as one commit holds them, or nothing."""
    listed = run_git(checkout, "ls-tree", "-z", commit, "--", INSTRUCTIONS)
    if not listed.startswith(FILES):
        return ""
    return run_git(checkout, "cat-file", "blob", listed.split()[2])


def take_work(checkout: Path, branch: str, head: str, bundle: bytes, *, default: str) -> None:
    """Move the checkout to the team's commit on the branch, or on no branch when branch is
    empty. What was not committed is dropped. All three values come from the container, so
    anything that would undo work or touch the default branch is refused."""
    _check_names(checkout, branch, head, default)
    env = quiet_git(checkout, {})
    if bundle:
        _take(checkout, head, bundle, env)
    exists = bool(branch) and _succeeds(checkout, "rev-parse", "-q", "--verify", _ref(branch))
    start = _ref(branch) if exists else "HEAD"
    if not _succeeds(checkout, "merge-base", "--is-ancestor", start, head):
        raise ValueError(f"The team's commit {head} does not build on {branch or 'the checkout'}.")
    _move(checkout, branch, head, exists=exists, env=env)


def _address(checkout: Path) -> str:
    """The server's address, without any name or password in it."""
    address = run_git(checkout, "config", "--get", "remote.origin.url").strip()
    parts = urlsplit(address)
    if parts.scheme not in ("http", "https"):
        return address
    return urlunsplit(parts._replace(netloc=parts.netloc.rpartition("@")[2]))


def _branch(checkout: Path) -> str:
    """The branch the checkout is on, or nothing when it is on none."""
    name = run_git(checkout, "rev-parse", "--abbrev-ref", "HEAD").strip()
    return "" if name == "HEAD" else name


def _merge(folder: Path, other: str, env: dict[str, str]) -> None:
    """Start the same merge in the clone. Conflicts are expected."""
    try:
        run_git(folder, *NO_HOOKS, "merge", "--no-commit", "--no-ff", other, added_env=env)
    except subprocess.CalledProcessError as error:
        if error.returncode != 1:
            raise


def _check_names(checkout: Path, branch: str, head: str, default: str) -> None:
    """Refuse a commit or branch name that is not one, and the default branch."""
    if not COMMIT.fullmatch(head):
        raise ValueError("The team's commit is not named by its full id.")
    if not branch:
        if _branch(checkout):
            raise ValueError("The team is on no branch, but the step works on one.")
        return
    odd = branch == "HEAD" or branch.startswith(("refs/", "heads/"))
    valid = BRANCH.fullmatch(branch) and _succeeds(checkout, "check-ref-format", _ref(branch))
    if odd or not valid or branch == default:
        raise ValueError(f"The team's work cannot go to the branch {branch!r}.")


def _ref(branch: str) -> str:
    """The full name of a branch."""
    return f"refs/heads/{branch}"


def _take(checkout: Path, head: str, bundle: bytes, env: dict[str, str]) -> None:
    """Add the bundle's commits, after making sure its newest one is the one named."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "bundle"
        path.write_bytes(bundle)
        try:
            listed = run_git(checkout, "bundle", "list-heads", str(path))
        except subprocess.CalledProcessError:
            raise ValueError("The commits sent are not a git bundle.") from None
    if listed.split()[:2] != [head, "HEAD"]:
        raise ValueError("The commits sent do not end at the commit named.")
    take_bundle(checkout, bundle, env)


def _move(checkout: Path, branch: str, head: str, *, exists: bool, env: dict[str, str]) -> None:
    """Drop what is not committed and go to the commit, never writing over a file that git does
    not keep."""

    def git(*words: str) -> None:
        """Run git in the checkout with nothing of the team's started."""
        try:
            run_git(checkout, *NO_HOOKS, *words, added_env=env)
        except subprocess.CalledProcessError as error:
            raise ValueError(f"The team's work was not taken: {error.stderr.strip()}") from None

    git("reset", "-q", "--hard")
    keep = "--no-overwrite-ignore"
    if not branch:
        git("checkout", "-q", keep, "--detach", head)
    elif not exists:
        git("checkout", "-q", keep, "-b", branch, head)
    else:
        if branch != _branch(checkout):
            git("checkout", "-q", keep, branch)
        git("merge", "-q", "--ff-only", keep, head)


def _succeeds(checkout: Path, *words: str) -> bool:
    """Whether a git question is answered with yes."""
    try:
        run_git(checkout, *words)
    except subprocess.CalledProcessError:
        return False
    return True
