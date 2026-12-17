"""Release helpers: one version in every stamped place, a bump, and release notes.

Why stamps: no GitHub or Claude Code context gives a reusable workflow or a plugin hook the
version it belongs to, so the version is written as a literal wherever it is needed. One release
PR changes them all with `python -m vidhi.release bump X.Y.Z`; vidhi-ai's tests and
`release.yml` (`check`) fail if any place disagrees.

Usage: `python -m vidhi.release check | bump X.Y.Z | notes X.Y.Z`.
"""

import re
import sys
from dataclasses import dataclass
from pathlib import Path

# A plain X.Y.Z version (one semver tag vX.Y.Z).
SEMVER = re.compile(r"\d+\.\d+\.\d+")
V = r"(\d+\.\d+\.\d+)"


@dataclass(frozen=True)
class Stamp:
    """One kind of place the version is written: which files, and a pattern whose group 1 is the
    version. Every match in every file counts."""

    glob: str
    pattern: re.Pattern[str]


STAMPS = (
    Stamp("pyproject.toml", re.compile(rf'(?m)^version = "{V}"$')),
    Stamp(".claude-plugin/plugin.json", re.compile(rf'"version": "{V}"')),
    # The launcher path names the version: each version has its own venv (vidhi.adapters.launcher).
    Stamp("hooks/hooks.json", re.compile(rf"/venv-{V}/")),
    # Reusable workflows check vidhi out at their own version.
    Stamp(".github/workflows/*.yml", re.compile(rf"(?m)^\s*ref: v{V}$")),
    # The review's default for the version of vidhi to run (an input a project leaves alone).
    Stamp(".github/workflows/*.yml", re.compile(rf'(?m)^\s*default: "v{V}"$')),
    # vidhi-ai's own project file, for the review of vidhi-ai by itself.
    Stamp(".harness/project.toml", re.compile(rf'(?m)^vidhi_version = "{V}"$')),
    Stamp("project-template/.harness/project.toml", re.compile(rf'(?m)^vidhi_version = "{V}"$')),
    Stamp("project-template/.claude/settings.json", re.compile(rf'"ref": "v{V}"')),
    Stamp("project-template/.github/workflows/*.yml", re.compile(rf"rsoman/vidhi-ai/\S+@v{V}")),
)


class ReleaseError(Exception):
    """A release step cannot go ahead; the message says why."""


def stamped_versions(root: Path) -> list[tuple[str, str]]:
    """(file, version) for every stamp found under root, file relative and in POSIX form.

    How: for each stamp kind, every file its glob finds, every match of its pattern. A file that
    a stamp names but holds no match is not listed, so the test that expects every place notices.
    """
    found: list[tuple[str, str]] = []
    for stamp in STAMPS:
        for path in sorted(root.glob(stamp.glob)):
            text = path.read_text(encoding="utf-8")
            relative = path.relative_to(root).as_posix()
            found += [(relative, match.group(1)) for match in stamp.pattern.finditer(text)]
    return found


def bump(root: Path, version: str) -> list[str]:
    """Write version into every stamped place under root; return the files changed.

    How: replace only group 1 of each match, keeping the text around it, so a workflow's
    indentation or a JSON file's layout is untouched. uv.lock is not stamped: run `uv lock`
    after a bump.
    """
    if not SEMVER.fullmatch(version):
        raise ReleaseError(f"'{version}' is not a version: use X.Y.Z, for example 0.2.0.")
    changed: list[str] = []
    for stamp in STAMPS:
        for path in sorted(root.glob(stamp.glob)):
            text = path.read_text(encoding="utf-8")
            new = restamp(text, stamp.pattern, version)
            if new != text:
                path.write_text(new, encoding="utf-8", newline="\n")
                changed.append(path.relative_to(root).as_posix())
    return changed


def restamp(text: str, pattern: re.Pattern[str], version: str) -> str:
    """text with every match of pattern carrying version in place of its group 1.

    Shared by bump and by harness-init, which writes the project template at its own version
    whatever the template file holds.
    """
    return pattern.sub(lambda m: _with_version(m, version), text)


def _with_version(match: re.Match[str], version: str) -> str:
    """The matched text with its version (group 1) replaced."""
    start = match.start(1) - match.start(0)
    end = match.end(1) - match.start(0)
    whole = match.group(0)
    return whole[:start] + version + whole[end:]


def notes(changelog: str, version: str) -> str:
    """The changelog section for version: the lines under `## X.Y.Z ...` up to the next `## `
    heading, trimmed. Without one the release stops, because every release must say what changed
    and how to upgrade."""
    heading = re.compile(rf"(?m)^## v?{re.escape(version)}\b.*$")
    found = heading.search(changelog)
    if found is None:
        raise ReleaseError(f"CHANGELOG.md has no section '## {version}': add the release notes.")
    rest = changelog[found.end() :]
    following = re.search(r"(?m)^## ", rest)
    return (rest[: following.start()] if following else rest).strip()


def main() -> None:
    """`python -m vidhi.release check | bump X.Y.Z | notes X.Y.Z`, run in the repository root.

    check prints the one version and exits 0, or lists each place and its version and exits 1;
    bump prints the files it changed; notes prints the section for release.yml. Usage errors exit
    2, release errors 1.
    """
    args = sys.argv[1:]
    root = Path.cwd()
    try:
        if args == ["check"]:
            found = stamped_versions(root)
            versions = {version for _, version in found}
            if len(versions) != 1:
                for path, version in found:
                    print(f"{path}: {version}", file=sys.stderr)
                sys.exit(1)
            print(versions.pop())
        elif len(args) == 2 and args[0] == "bump":
            print("\n".join(bump(root, args[1])))
        elif len(args) == 2 and args[0] == "notes":
            print(notes((root / "CHANGELOG.md").read_text(encoding="utf-8"), args[1]))
        else:
            print(
                "usage: python -m vidhi.release check | bump X.Y.Z | notes X.Y.Z", file=sys.stderr
            )
            sys.exit(2)
    except (ReleaseError, OSError) as error:
        print(error, file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
