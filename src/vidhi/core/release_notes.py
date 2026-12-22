"""What the harness's release notes ask a project to do. Plain functions on text."""

import re

VERSION = re.compile(r"\d+\.\d+\.\d+")
UPGRADE_SECTION = re.compile(r"(?ms)^### Upgrade[ \t]*$(.*?)(?=^### |\Z)")
# One change in the notes: a line starting "- " and the indented lines under it.
CHANGE = re.compile(r"(?m)^- .*(?:\n(?:[ \t].*)?)*")
UPGRADE_PARAGRAPH = re.compile(r"(?ms)^[ \t]*Upgrade:.*?(?=\n[ \t]*\n|\Z)")
TITLE = re.compile(r"(?s)^- \*\*(.*?)\*\*")


def numbers(version: str) -> tuple[int, ...]:
    """X.Y.Z as numbers, so that versions sort in the right order."""
    return tuple(int(part) for part in version.split("."))


def between(released: list[str], found: list[str], target: str) -> list[str]:
    """The released versions passed on the way from the versions found to target, oldest first.

    Found values that are not versions, such as a branch name, are left out.
    """
    known = [numbers(version) for version in found if VERSION.fullmatch(version)]
    if not known:
        return []
    low, high = min(*known, numbers(target)), max(*known, numbers(target))
    return sorted((v for v in released if low < numbers(v) <= high), key=numbers)


def must_do(notes: str) -> str:
    """The parts of one release's notes that ask something of a project.

    These are each change marked as breaking, the Upgrade section and each "Upgrade:" paragraph.
    Notes with none of these are returned whole, so that nothing is hidden.
    """
    notes = notes.replace("\r\n", "\n").strip()
    parts: list[str] = []
    for change in CHANGE.findall(UPGRADE_SECTION.sub("", notes)):
        change = change.strip()
        title = TITLE.match(change)
        name = " ".join(title.group(1).split()) if title else ""
        if name.startswith("Breaking"):
            parts.append(change)
            continue
        for paragraph in UPGRADE_PARAGRAPH.findall(change):
            if not paragraph.strip().startswith("Upgrade: nothing to change."):
                parts.append(f"- {name}\n{paragraph}" if name else paragraph)
    parts += [section.strip() for section in UPGRADE_SECTION.findall(notes)]
    return "\n\n".join(parts) if parts else notes
