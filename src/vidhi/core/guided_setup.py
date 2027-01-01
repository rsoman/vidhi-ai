"""The setup steps of `vidhi init`: what a step can be, and which one comes next."""

import hashlib
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import Enum
from typing import Protocol


class State(Enum):
    """What looking at a step found."""

    DONE = "done"
    CAN_DO = "can_do"
    ASK = "ask"
    OWNER = "owner"
    LEFT = "left"


@dataclass(frozen=True)
class Question:
    """One thing to ask, with the suggested answer if there is one."""

    key: str
    label: str
    default: str | None = None


@dataclass(frozen=True)
class Found:
    """A step's state, what to show for it, what to ask, and a command or page the owner may
    run or open."""

    state: State
    text: str = ""
    questions: tuple[Question, ...] = ()
    command: tuple[str, ...] = ()
    page: str = ""


DONE = Found(State.DONE)


class StepFailed(Exception):
    """A change could not be made; the message says why and what to do."""


class Step(Protocol):
    """One setup step. It reads the real world each time, so nothing about progress is saved."""

    id: str
    title: str

    def look(self, answers: Mapping[str, str]) -> Found:
        """The step's state today."""
        ...

    def apply(self, answers: Mapping[str, str]) -> str:
        """Make the change and say what was made, or raise StepFailed."""
        ...


@dataclass(frozen=True)
class Walk:
    """How far setup is: what is done, what is left for later, and the step to deal with now."""

    done: tuple[str, ...]
    left: tuple[str, ...]
    current: tuple[Step, Found] | None


def walk(steps: Iterable[Step], answers: Mapping[str, str]) -> Walk:
    """Look at the steps in order and stop at the first one that is not done and not left."""
    done: list[str] = []
    left: list[str] = []
    for step in steps:
        found = step.look(answers)
        if found.state is State.DONE:
            done.append(step.title)
        elif found.state is State.LEFT:
            left.append(found.text)
        else:
            return Walk(tuple(done), tuple(left), (step, found))
    return Walk(tuple(done), tuple(left), None)


def shown_code(step_id: str, found: Found) -> str:
    """A short code of what was shown, so a yes counts only for that."""
    return hashlib.sha256(f"{step_id}\n{found.text}".encode()).hexdigest()[:8]


def version_of(printed: str) -> str | None:
    """The first X.Y.Z in what a tool printed about itself."""
    found = re.search(r"\d+\.\d+\.\d+", printed)
    return found.group(0) if found else None


def older(version: str, oldest: str) -> bool:
    """Whether a version is older than the oldest one accepted."""
    return [int(part) for part in version.split(".")] < [int(part) for part in oldest.split(".")]


# The programs setup needs, with the oldest version accepted ("" for any).
TOOLS: dict[str, str] = {"git": "", "gh": "", "claude": "2.1.295", "uv": ""}
_CLAUDE = "curl -fsSL https://claude.ai/install.sh | bash"
_UV = "curl -LsSf https://astral.sh/uv/install.sh | sh"
# How to install each program, by the name Python gives the system.
INSTALL: dict[str, dict[str, str]] = {
    "Windows": {
        "git": "winget install --id Git.Git -e",
        "gh": "winget install --id GitHub.cli -e",
        "claude": "irm https://claude.ai/install.ps1 | iex",
        "uv": "winget install --id astral-sh.uv -e",
    },
    "Darwin": {"git": "brew install git", "gh": "brew install gh", "claude": _CLAUDE, "uv": _UV},
    "Linux": {
        "git": "sudo apt install git (on Debian or Ubuntu; else https://git-scm.com/downloads/linux)",
        "gh": "sudo apt install gh (on Debian or Ubuntu; else https://cli.github.com)",
        "claude": _CLAUDE,
        "uv": _UV,
    },
}
