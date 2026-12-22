"""Run records.

One marker per step run, posted by harness-step (or the workflow), never by an agent:
<!-- harness-run v1 project=<id> role=<role> step=<step> round=<n> harness=<hash>
     vidhi=<version> rules=<rules hash> head=<sha>
     turns=<n> duration_s=<n> in=<n> out=<n> cache_read=<n> cache_write=<n> est_usd=<x>
     outcome=ok|stuck|error [freeze=<sha>] -->
Tokens come from the result message's modelUsage, which also counts subagents.
"""

import hashlib
import re
import shlex
from dataclasses import dataclass
from datetime import datetime
from importlib.metadata import version
from pathlib import Path
from typing import Any, cast
from urllib.parse import quote

from vidhi.core.github import Comment
from vidhi.core.markers import Marker, read_markers
from vidhi.core.project import Project
from vidhi.core.rules import resolve_rules, rules_hash
from vidhi.core.steps import STEP_ROLES

# How run records write times: 2026-12-07T13:20:00Z.
TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"

# Project files that also change how a step runs. The agents and skills are the plugin's own and are
# covered by the vidhi version.
HASHED = (".claude/settings.json", ".harness/project.toml")
# A run record comment as format_record writes it: one summary line (optional, for records written
# by hand in tests or older versions), then the marker, nothing else.
WHOLE_RECORD = re.compile(r"(?:Run record: [^\n]*\n)?<!-- harness-run v1 [^<>]* -->")


@dataclass(frozen=True)
class Usage:
    """What one step run cost: turns, seconds, tokens by kind, and Claude's own cost estimate."""

    turns: int
    duration_s: int
    input: int
    output: int
    cache_read: int
    cache_write: int
    est_usd: float
    # False for a run that cannot report tokens (the interview in a terminal): the record then says
    # "usage=unknown" and leaves the counts out, so no one reads them as 0.
    counted: bool = True

    @staticmethod
    def from_result(result: dict[str, Any]) -> "Usage":
        """Read the usage from Claude Code's JSON result message.

        How: tokens are summed over every model in modelUsage, which also counts subagents and the
        small model Claude Code uses on the side; missing fields count as 0.
        """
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
    """ok, stuck (the turn cap was reached) or error, from the result message.

    A result that says is_error is an error even when its subtype is "success": Claude Code
    reports a failed request (a refused model, a missing sign-in) that way.
    """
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
    """What a run ran with and when, for comparing runs across models and providers, and where its
    transcript is.

    models, command and prompt are percent-encoded in the marker: command and prompt hold spaces,
    and models come from Claude's output, so a crafted model name must not be able to add a field
    (such as freeze=) or end the comment early. command keeps its word boundaries (shlex.join), so
    the exact words can be read back with shlex.split. transcript is encoded too (keeping ":"),
    since its file name holds the project id. The other values are made by the harness from plain
    characters and are written as they are. started and ended are UTC times such as
    2026-12-07T13:20:00Z. transcript is the pointer save_transcript returned ("local:<file>" or
    "missing"), or for a run on GitHub "artifact:<file>" or "not-kept:public-repository". ran_on and
    run_url say where it ran: a run on GitHub adds ran_on=github and run=<link to the Actions run>;
    a run on the owner's computer adds neither, so its record is as before.
    """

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

    def fields(self) -> list[str]:
        """The marker fields, in a fixed order. No models (a run that never reached one) is
        written as "none", so the field is always there."""
        # safe="" encodes every space, "<", ">", "=" and "/", so each value stays one field and
        # cannot end the HTML comment early.
        return [
            f"provider={self.provider}",
            f"models={quote(','.join(sorted(self.models)), safe='') or 'none'}",
            *self._model_fields(),
            f"command={quote(shlex.join(self.command), safe='')}",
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
        return text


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
) -> str:
    """The run record comment: a one-line summary for people, then the machine-readable marker.

    freeze is added only by a clean test review; the CI test guard reads it as the freeze point.
    details adds the provider, models, command, prompt, times and transcript pointer; harness-step
    always passes them, and records written before them still read. ran_by is the login of who ran
    the step (encoded, so it stays one field).
    """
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
    if freeze:
        parts.append(f"freeze={freeze}")
    summary = f"Run record: `{step}` round {round_number} by {role}, {outcome}."
    if details is not None:
        summary += details.summary()
    return f"{summary}\n<!-- harness-run v1 {' '.join(parts)} -->"


def _usage_fields(usage: Usage) -> list[str]:
    """The marker fields for what a run cost, or only its time and "usage=unknown" when the run
    cannot report tokens."""
    if not usage.counted:
        return [f"duration_s={usage.duration_s}", "usage=unknown"]
    return [
        f"turns={usage.turns}",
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
    """Run records in comment order, only from trusted accounts (the owner, the agent App, Actions)
    and only as whole comments of their own.

    Why whole comments: the ledger and other harness posts quote text that agents wrote, so a
    marker inside a longer comment could be one an agent planted (for example a fake freeze point
    in a finding's reply). A real run record is exactly what format_record writes: one summary
    line, then the marker, nothing else.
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
    """Short hash of everything that decides how a step runs.

    Why: metrics compare runs only under the same harness, so any change that could change an
    agent's behaviour must change this value.

    How: hash the vidhi version (which fixes the plugin's agents, skills and generic rules), the
    resolved rules for the step's role (so a project's rule override counts), the project's own
    settings files, and the model and turn cap of the step (the step's own model when the project
    names one, else the project's).
    """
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
