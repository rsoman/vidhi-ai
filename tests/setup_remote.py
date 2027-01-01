"""A pretend GitHub whose repositories are real bare Git repositories in a temporary folder."""

import base64
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from tests.ghfake import FakeGh
from vidhi.adapters.github_cli import GhResult


def git(root: Path, *args: str) -> str:
    """Run git with a test identity and return what it printed."""
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
    done = subprocess.run(
        ["git", "-C", str(root), *identity, *args], check=True, capture_output=True, text=True
    )
    return done.stdout


@dataclass
class RemoteGh(FakeGh):
    """FakeGh that reads files, commits and branches from bare repositories."""

    folder: Path = field(default_factory=Path)
    # The pull requests opened: number -> branch.
    opened: dict[int, str] = field(default_factory=dict[int, str])
    # "User" or "Organization": what kind of account owns the repository.
    owner_type: str = "User"

    def bare(self, repository: str) -> Path:
        """Where a repository is kept, whether or not it exists yet."""
        return self.folder / f"{repository.replace('/', '__')}.git"

    def create(self, repository: str) -> None:
        """Make an empty repository."""
        subprocess.run(
            ["git", "init", "-q", "--bare", "-b", "main", str(self.bare(repository))], check=True
        )

    def files(self, ref: str = "main") -> list[str]:
        """The files of a branch of the project's repository."""
        return git(self.bare(self.repository), "ls-tree", "-r", "--name-only", ref).split()

    def show(self, path: str, ref: str = "main") -> str:
        """One file of a branch."""
        return git(self.bare(self.repository), "show", f"{ref}:{path}")

    def api(self, method: str, path: str, body: dict[str, Any] | None = None) -> GhResult:
        answer = self._remote(method, path, body)
        if answer is None:
            return super().api(method, path, body)
        self.calls.append((method, path, body))
        return answer

    def _remote(  # noqa: C901, PLR0912 (one branch for each call a test needs)
        self, method: str, path: str, body: dict[str, Any] | None
    ) -> GhResult | None:
        """The calls that a repository on disk answers; None for every other call."""
        if any(
            key.split(" ", 1)[0] == method and key.split(" ", 1)[1] == path for key in self.refuse
        ):
            return None
        if method == "POST" and path in ("user/repos", "orgs/acme/repos"):
            assert body is not None
            owner = "acme" if path.startswith("orgs") else self.login
            self.repository = f"{owner}/{body['name']}"
            self.private = bool(body["private"])
            self.create(self.repository)
            return _ok({"full_name": self.repository})
        if method == "PATCH" and path == f"repos/{self.repository}":
            self.private = bool((body or {}).get("private", self.private))
            return _ok({})
        name = path.split("?")[0]
        parts = name.split("/")
        if parts[0] != "repos" or len(parts) < 3:
            return None
        repository = "/".join(parts[1:3])
        bare = self.bare(repository)
        if method == "GET" and len(parts) == 3:
            if not bare.is_dir():
                return _missing()
            facts = {"default_branch": self.default_branch, "full_name": repository}
            owner = {"login": parts[1], "type": self.owner_type}
            return _ok({**facts, "private": self.private, "owner": owner})
        rest = "/".join(parts[3:])
        if method == "PUT" and rest.startswith("contents/"):
            return self._put(bare, rest.removeprefix("contents/"), body or {})
        if method == "GET" and rest == "commits":
            if _has_commits(bare):
                return _ok([{}])
            return GhResult(ok=False, status=409, data=None, error="Git Repository is empty.")
        if method == "GET" and rest.startswith("contents/"):
            ref = path.split("ref=")[1] if "ref=" in path else "main"
            try:
                text = git(bare, "show", f"{ref}:{rest.removeprefix('contents/')}")
            except subprocess.CalledProcessError:
                return _missing()
            return _ok({"content": base64.b64encode(text.encode()).decode()})
        if rest == "pulls" and method == "POST":
            assert body is not None
            number = len(self.opened) + 1
            self.opened[number] = str(body["head"])
            return _ok({"number": number, "html_url": self._url(number)})
        if rest == "pulls":
            return _ok([self._pull(number) for number in self.opened])
        if rest.startswith("pulls/") and rest.endswith("/files"):
            branch = self.opened[int(parts[4])]
            changed = git(bare, "diff", "--name-only", f"main...{branch}").split()
            return _ok([{"filename": each} for each in changed])
        return None

    def _put(self, bare: Path, name: str, body: dict[str, Any]) -> GhResult:
        """Commit one file on the default branch, as GitHub's contents API does."""
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            git(work, "clone", "-q", str(bare), ".")
            (work / name).write_bytes(base64.b64decode(str(body["content"])))
            git(work, "commit", "-q", "-am", str(body["message"]))
            git(work, "push", "-q", "origin", "HEAD")
        return _ok({})

    def _url(self, number: int) -> str:
        return f"https://github.com/{self.repository}/pull/{number}"

    def _pull(self, number: int) -> dict[str, Any]:
        repository = "x/fork" if number in self.forks else self.repository
        head = {"ref": self.opened[number], "repo": {"full_name": repository}}
        return {"number": number, "html_url": self._url(number), "head": head}


def _has_commits(bare: Path) -> bool:
    return bare.is_dir() and bool(git(bare, "for-each-ref").strip())


def _ok(data: Any) -> GhResult:
    return GhResult(ok=True, status=200, data=data, error="")


def _missing() -> GhResult:
    return GhResult(ok=False, status=404, data=None, error="Not Found (HTTP 404)")
