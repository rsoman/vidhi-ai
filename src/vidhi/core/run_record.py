"""The record of one step run, posted as a comment by the harness and never by an agent."""

import hashlib
import re
import shlex
from dataclasses import dataclass
from datetime import datetime
from importlib.metadata import version
from pathlib import Path, PureWindowsPath
from typing import Any, cast
from urllib.parse import quote

from vidhi.core.claude_sign_in import Kind
from vidhi.core.github import Comment
from vidhi.core.markers import Marker, read_markers
from vidhi.core.project import Project
from vidhi.core.rules import resolve_rules, rules_hash
from vidhi.core.run_figures import run_figures
from vidhi.core.steps import STEP_NAMES, STEP_ROLES

# How run records write times: 2026-12-07T13:20:00Z.
TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"

# Project files that also change how a step runs. The agents and skills are the plugin's own and are
# covered by the vidhi version.
HASHED = (".claude/settings.json", ".harness/project.toml")
# Command options followed by a place on the computer that ran the step. Its folders can name the
# person, so a record keeps only the last part.
PATH_OPTIONS = ("--settings", "--plugin-dir")
# A run record comment as format_record writes it: one summary line (optional, for records written
# by hand in tests or older versions), then the marker, nothing else.
WHOLE_RECORD = re.compile(r"(?:Run record: [^\n]*\n)?<!-- harness-run v1 [^<>]* -->")


@dataclass(frozen=True)
class Usage:
    """What one step run cost: turns, seconds, tokens by kind, and Claude's own cost estimate."""

    # None when the run's turns are not counted.
    turns: int | None
    duration_s: int
    input: int
    output: int
    cache_read: int
    cache_write: int
    est_usd: float
    # False when the tokens are not known: the record then says "usage=unknown" and leaves the
    # counts out, so no one reads them as 0.
    counted: bool = True
    # The issue whose record already holds these numbers; this one then holds none.
    usage_on: int = 0

    @property
    def holds_numbers(self) -> bool:
        """Whether this record may hold the turns, tokens and cost of the run."""
        return not self.usage_on and self.counted

    def figures(self) -> str:
        """The time, turns and estimated cost that the record's first line shows."""
        return run_figures(
            duration_s=self.duration_s,
            turns=self.turns if self.holds_numbers else None,
            cost_usd=self.est_usd if self.holds_numbers else None,
        )

    @staticmethod
    def from_result(result: dict[str, Any]) -> "Usage":
        """Read the token counts and cost from Claude Code's final message, for all models used."""
        totals = {
            "inputTokens": 0,
            "outputTokens": 0,
            "cacheReadInputTokens": 0,
            "cacheCreationInputTokens": 0,
        }
        models = cast(dict[str, dict[str, Any]], result.get("modelUsage") or {})
        for model in models.values():
            for key in totals:
                totals[key] += int(model.get(key, 0))
        return Usage(
            turns=int(result.get("num_turns", 0)),
            duration_s=round(int(result.get("duration_ms", 0)) / 1000),
            input=totals["inputTokens"],
            output=totals["outputTokens"],
            cache_read=totals["cacheReadInputTokens"],
            cache_write=totals["cacheCreationInputTokens"],
            est_usd=float(result.get("total_cost_usd") or 0.0),
        )


def outcome_of(result: dict[str, Any]) -> str:
    """Whether the run ended well, got stuck at the turn limit, or failed."""
    subtype = result.get("subtype")
    if result.get("is_error") is True and subtype == "success":
        return "error"
    if subtype == "success":
        return "ok"
    if subtype == "error_max_turns":
        return "stuck"
    return "error"


@dataclass(frozen=True)
class RunDetails:
    """What a run ran with, when and where, so runs can be compared later."""

    provider: str
    models: tuple[str, ...]
    command: tuple[str, ...]
    prompt: str
    started: str
    ended: str
    transcript: str
    ran_on: str = "local"
    run_url: str = ""
    # The model the harness asked for (Project.model_for) and where it came from: "step" or
    # "project". Empty only in records built without it.
    model: str = ""
    model_from: str = ""
    # The websites and requests the team's container was refused.
    refused: tuple[str, ...] = ()

    def fields(self) -> list[str]:
        """The marker fields, in a fixed order. No models (a run that never reached one) is
        written as "none", so the field is always there."""
        # safe="" encodes every space, "<", ">", "=" and "/", so each value stays one field and
        # cannot end the HTML comment early.
        return [
            f"provider={self.provider}",
            f"models={quote(','.join(sorted(self.models)), safe='') or 'none'}",
            *self._model_fields(),
            f"command={quote(shlex.join(_without_folders(self.command)), safe='')}",
            f"prompt={quote(self.prompt, safe='')}",
            f"started={self.started}",
            f"ended={self.ended}",
            # The file name holds the project id from the settings; ":" stays readable.
            f"transcript={quote(self.transcript, safe=':')}",
            *self._place_fields(),
        ]

    def _model_fields(self) -> list[str]:
        """model and model_from, when known. The model comes from the project's settings, so it
        is encoded like models: a crafted name must stay one field."""
        if not self.model:
            return []
        return [f"model={quote(self.model, safe='')}", f"model_from={self.model_from}"]

    def _place_fields(self) -> list[str]:
        """ran_on and run for a run that was not on the owner's computer; none for one that was.
        The link is encoded like the other values, so it stays one field."""
        if self.ran_on == "local":
            return []
        return [f"ran_on={self.ran_on}", f"run={quote(self.run_url, safe='') or 'none'}"]

    def summary(self) -> str:
        """What the run record's first line adds for people: where it ran, with the link, and
        why a transcript was not kept. Empty for a run on the owner's computer."""
        if self.ran_on != "github":
            return ""
        text = f" Ran on GitHub: {self.run_url or 'no link'}."
        if self.transcript.startswith("not-kept:"):
            text += (
                " Transcript not kept: the repository is public, and anyone signed in to GitHub "
                "can download a public repository's run files."
            )
        return text + self._refusals()

    def _refusals(self) -> str:
        """The first few refusals, and how many more there were."""
        if not self.refused:
            return ""
        more = len(self.refused) - REFUSALS_SHOWN
        rest = f" And {more} more." if more > 0 else ""
        return " " + " ".join(self.refused[:REFUSALS_SHOWN]) + rest


REFUSALS_SHOWN = 5


def _without_folders(command: tuple[str, ...]) -> list[str]:
    """The command with each file or folder cut down to its own name."""
    words = list(command)
    for index in range(1, len(words)):
        if words[index - 1] in PATH_OPTIONS:
            # This reads both "\\" and "/", whichever computer wrote the path.
            words[index] = PureWindowsPath(words[index]).name
    return words


# Exempt from the argument limit: one argument per field of the run record, each named at
# every call.
def format_record(  # noqa: PLR0913
    project: Project,
    *,
    role: str,
    step: str,
    round_number: int,
    harness: str,
    head: str,
    usage: Usage,
    outcome: str,
    freeze: str | None = None,
    rules: str = "none",
    details: RunDetails | None = None,
    ran_by: str = "unknown",
    sign_in: Kind | None = None,
) -> str:
    """The run record comment: a summary line for people and a hidden line for the harness."""
    parts = [
        f"project={project.id}",
        f"role={role}",
        f"step={step}",
        f"round={round_number}",
        f"harness={harness}",
        f"vidhi={vidhi_version()}",
        f"rules={rules}",
        f"head={head or 'none'}",
        f"ran_by={quote(ran_by, safe='') or 'unknown'}",
        *_usage_fields(usage),
        f"outcome={outcome}",
    ]
    if details is not None:
        parts += details.fields()
    if sign_in:
        parts.append(f"sign_in={sign_in.name}")
    if freeze:
        parts.append(f"freeze={freeze}")
    name = STEP_NAMES.get(step, step)
    summary = f"Run record: {name}, round {round_number} by {role}, {outcome}."
    figures = usage.figures()
    if figures:
        summary += f" {figures}."
    if details is not None:
        summary += details.summary()
    if sign_in:
        summary += f" {sign_in.record_words}"
    return f"{summary}\n<!-- harness-run v1 {' '.join(parts)} -->"


def _usage_fields(usage: Usage) -> list[str]:
    """The marker fields for what a run cost. Only its time is written when the numbers are on
    another issue or not known."""
    if not usage.holds_numbers:
        why = f"usage_on={usage.usage_on}" if usage.usage_on else "usage=unknown"
        return [f"duration_s={usage.duration_s}", why]
    turns = [] if usage.turns is None else [f"turns={usage.turns}"]
    return [
        *turns,
        f"duration_s={usage.duration_s}",
        f"in={usage.input}",
        f"out={usage.output}",
        f"cache_read={usage.cache_read}",
        f"cache_write={usage.cache_write}",
        f"est_usd={usage.est_usd:.4f}",
    ]


def read_run_records(
    comments: list[Comment], *, project: str, trusted: frozenset[str]
) -> list[Marker]:
    """The run records on a PR. Only whole comments from trusted accounts count, so a record quoted
    inside another comment is ignored.
    """
    records: list[Marker] = []
    for comment in comments:
        if comment.author in trusted and WHOLE_RECORD.fullmatch(comment.body.strip()):
            records.extend(read_markers(comment.body, kind="run", project=project))
    return records


def vidhi_version() -> str:
    """The installed vidhi package version, recorded with every run."""
    return version("vidhi")


def step_rules_hash(project: Project, *, role: str, generic_dir: Path | None) -> str:
    """The rules hash for a role in this project, as `harness-rules show <role>` prints it, or
    "none" when the generic rules folder is not known (only in tests; harness-step refuses).
    """
    if generic_dir is None:
        return "none"
    return rules_hash(resolve_rules(generic_dir, project.root, project.stack, role))


def harness_hash(project: Project, *, step: str, generic_dir: Path | None) -> str:
    """A short code that changes when anything that affects how a step runs changes."""
    digest = hashlib.sha256()
    digest.update(vidhi_version().encode())
    role = STEP_ROLES.get(step, "")
    digest.update(step_rules_hash(project, role=role, generic_dir=generic_dir).encode())
    for name in HASHED:
        path = project.root / name
        if path.is_file():
            digest.update(name.encode())
            digest.update(path.read_bytes())
    digest.update(f"{project.model_for(step).name}:{project.caps.get(step, 0)}".encode())
    return digest.hexdigest()[:12]


def seconds_between(started: str, ended: str) -> int:
    """How many whole seconds passed between two UTC times written as 2026-12-07T13:20:00Z."""
    start = datetime.strptime(started, TIME_FORMAT)
    end = datetime.strptime(ended, TIME_FORMAT)
    return int((end - start).total_seconds())
