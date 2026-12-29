"""Makes the team its own clone of the harness's checkout, and brings its commits back."""

import posixpath
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from vidhi.adapters.git import NO_HOOKS, run_git
from vidhi.adapters.git_branch import current_branch
from vidhi.adapters.git_bundle import SETTINGS_FOLDER, quiet_git, take_bundle
from vidhi.core.box_commands import BRANCH, COMMIT

INSTRUCTIONS = "CLAUDE.md"
# First words of a branch name that git would read in place of another ref.
TAKEN_FOR_ANOTHER = ("refs", "heads", "remotes", "origin", "tags")
# How git marks an ordinary file and one that can be run. Links and other kinds are left out.
FILES = ("100644", "100755")
LINK = "120000"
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
    refs = ["+refs/remotes/origin/*:refs/remotes/origin/*", "^refs/remotes/origin/HEAD"]
    refs.append("+refs/tags/*:refs/tags/*")
    run_git(folder, *fetch, "HEAD", *refs, added_env=env)
    head = run_git(checkout, "rev-parse", "HEAD").strip()
    branch = current_branch(checkout)
    where = ("-B", branch) if branch else ("--detach",)
    run_git(folder, *NO_HOOKS, "checkout", "-q", *where, head, added_env=env)
    server = f"refs/remotes/origin/{branch}"
    if branch and _succeeds(folder, "rev-parse", "-q", "--verify", server):
        run_git(folder, "branch", "-q", "-u", server)
    merging = checkout / run_git(checkout, "rev-parse", "--git-path", "MERGE_HEAD").strip()
    if merging.is_file():
        other = merging.read_text(encoding="ascii").split()[0]
        run_git(folder, *fetch, other, added_env=env)
        _merge(folder, other, {**env, **MERGE_NAME})


def start_on(checkout: Path, folder: Path, branch: str) -> bool:
    """Put the team's clone on a branch the server has. False when there is no such branch."""
    server = f"refs/remotes/origin/{branch}"
    if not branch or not _succeeds(folder, "rev-parse", "-q", "--verify", server):
        return False
    env = quiet_git(checkout, {})
    run_git(folder, *NO_HOOKS, "checkout", "-q", "-B", branch, server, added_env=env)
    run_git(folder, "branch", "-q", "-u", server)
    return True


def default_settings(checkout: Path, commit: str, folder: Path) -> None:
    """Write the harness settings of one commit into a folder, leaving the checkout as it is.
    A setting that is not an ordinary file raises ValueError."""
    folder.mkdir(parents=True, exist_ok=True)
    listed = run_git(checkout, "ls-tree", "-r", "-z", commit, "--", SETTINGS_FOLDER)
    for entry in filter(None, listed.split("\0")):
        about, name = entry.split("\t", 1)
        mode, _, blob = about.split()
        if mode not in FILES:
            raise ValueError(f"{name} on the default branch must be an ordinary file.")
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        text = run_git(checkout, "cat-file", "blob", blob)
        target.write_bytes(text.encode("utf-8", errors="surrogateescape"))


def default_instructions(checkout: Path, commit: str) -> str:
    """The instructions for Claude as one commit holds them, or nothing. A link to another file
    of the commit is followed; one that leads elsewhere raises ValueError."""
    mode, blob = _entry(checkout, commit, INSTRUCTIONS)
    if mode == LINK:
        target = posixpath.normpath(run_git(checkout, "cat-file", "blob", blob))
        outside = target.startswith(("/", "../")) or target == ".."
        mode, blob = ("", "") if outside else _entry(checkout, commit, target)
        if mode not in FILES:
            raise ValueError(f"{INSTRUCTIONS} must lead to a file of the project.")
    return run_git(checkout, "cat-file", "blob", blob) if mode in FILES else ""


def take_work(checkout: Path, branch: str, head: str, bundle: bytes, *, default: str) -> None:
    """Move the checkout to the team's commit on the step's branch, or on no branch when branch
    is empty. The caller chooses the branch; the commit and bundle come from the container. A
    move that would undo work or touch the default branch raises ValueError and leaves every
    branch as it was. What was not committed is dropped either way."""
    _check_names(checkout, branch, head, default)
    env = quiet_git(checkout, {})
    if bundle:
        _take(checkout, head, bundle, env)
    start = _start(checkout, branch)
    if not _succeeds(checkout, "cat-file", "-e", f"{head}^{{commit}}"):
        raise ValueError(f"The team's commit {head} is not in the checkout.")
    if start and not _succeeds(checkout, "merge-base", "--is-ancestor", start, head):
        raise ValueError(f"The team's commit {head} does not build on {branch or 'the checkout'}.")
    _move(checkout, branch, head, env)


def _entry(checkout: Path, commit: str, path: str) -> tuple[str, str]:
    """The kind and content id of one path in a commit, both empty when it is not there."""
    listed = run_git(checkout, "ls-tree", "-z", commit, "--", path)
    words = listed.split("\t", 1)[0].split()
    return (words[0], words[2]) if words else ("", "")


def _address(checkout: Path) -> str:
    """The server's address, without any name or password in it."""
    address = run_git(checkout, "config", "--get", "remote.origin.url").strip()
    parts = urlsplit(address)
    if parts.scheme not in ("http", "https"):
        return address
    return urlunsplit(parts._replace(netloc=parts.netloc.rpartition("@")[2]))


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
    current = current_branch(checkout)
    if not branch:
        if current:
            raise ValueError("The team is on no branch, but the step works on one.")
        return
    odd = branch == "HEAD" or branch.split("/")[0] in TAKEN_FOR_ANOTHER
    valid = BRANCH.fullmatch(branch) and _succeeds(checkout, "check-ref-format", _ref(branch))
    unchanged = branch == current and head == run_git(checkout, "rev-parse", "HEAD").strip()
    if odd or not valid or (branch == default and not unchanged):
        raise ValueError(f"The team's work cannot go to the branch {branch!r}.")
    held = run_git(checkout, "worktree", "list", "--porcelain").splitlines()
    if branch != current and f"branch {_ref(branch)}" in held:
        raise ValueError(f"The branch {branch!r} is in use in another folder.")


def _start(checkout: Path, branch: str) -> str:
    """What the team's commit has to build on: the branch here, else on the server, else nothing
    for a branch nobody had. With no branch it is the checked-out commit."""
    if not branch:
        return "HEAD"
    for ref in (_ref(branch), f"refs/remotes/origin/{branch}"):
        if _succeeds(checkout, "rev-parse", "-q", "--verify", ref):
            return ref
    return ""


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
    try:
        take_bundle(checkout, bundle, env)
    except subprocess.CalledProcessError:
        raise ValueError("The commits sent could not be read.") from None


def _move(checkout: Path, branch: str, head: str, env: dict[str, str]) -> None:
    """Drop what is not committed and go to the commit in one step, never writing over a file
    that git does not keep."""
    where = ("-B", branch) if branch else ("--detach",)
    try:
        run_git(checkout, *NO_HOOKS, "reset", "-q", "--hard", added_env=env)
        words = ("checkout", "-q", "--no-overwrite-ignore", *where, head)
        run_git(checkout, *NO_HOOKS, *words, added_env=env)
    except subprocess.CalledProcessError as error:
        # Git may have written the files before it found that it could not move the branch.
        run_git(checkout, *NO_HOOKS, "reset", "-q", "--hard", added_env=env)
        raise ValueError(f"The team's work was not taken: {error.stderr.strip()}") from None


def _succeeds(checkout: Path, *words: str) -> bool:
    """Whether a git question is answered with yes."""
    try:
        run_git(checkout, *words)
    except subprocess.CalledProcessError:
        return False
    return True
