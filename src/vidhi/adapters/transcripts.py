"""Keeping each team run's transcript, and naming the provider it ran on (spec 002 AC43, AC44).

Why: evals and model comparisons need the whole run, not only its result, and a run record must
say which provider and models produced it. The transcript stays on the machine that ran the step
and is never posted on GitHub, because a PR comment is readable by everyone with access to the
PR and keeps its edit history.
"""

import os
import re
import sys
from pathlib import Path

from vidhi.core.secret_scan import mask

# Where transcripts go when the person has not chosen a folder: under their home folder, outside
# every repository, so a transcript is never committed by accident.
DEFAULT_FOLDER = Path.home() / ".vidhi" / "transcripts"
FOLDER_VARIABLE = "VIDHI_TRANSCRIPTS_DIR"
# The shapes of model ids per provider. Inferred from published examples, not from a spec:
# Bedrock ids and inference profiles hold "anthropic.claude" (us.anthropic.claude-...-v1:0) or are
# ARNs; Vertex ids carry a version after "@" (claude-...@20250514); Anthropic's own API uses plain
# "claude-..." ids. Anything else (a gateway, a custom name) is "unknown", never guessed.
BEDROCK_MODEL = re.compile(r"^arn:aws[a-z-]*:bedrock:|(^|\.)anthropic\.claude")
VERTEX_MODEL = re.compile(r"^claude-[^@\s]+@[\w.-]+$")
# A bracketed suffix such as "[1m]" (a long-context variant) may follow an Anthropic id.
ANTHROPIC_MODEL = re.compile(r"^claude-[A-Za-z0-9.-]+(\[[a-z0-9]+\])?$")
# What the run record says when no transcript could be written.
MISSING = "missing"


def provider_of(models: tuple[str, ...]) -> str:
    """The provider the run used, read from the model ids in its result: anthropic, bedrock,
    vertex or unknown.

    Why from the model ids: the provider can be chosen in several places (the environment,
    Claude Code's settings files, a gateway URL), and the harness cannot see them all, but every
    provider names its models in its own way, and the result message lists the ids the run used.
    How: classify each id by BEDROCK_MODEL, VERTEX_MODEL and ANTHROPIC_MODEL; if every id gives
    the same provider, that is the answer; no ids, an id of no known shape, or a mix give
    "unknown".
    """
    found = {_provider_of_model(model) for model in models}
    return found.pop() if len(found) == 1 else "unknown"


def _provider_of_model(model: str) -> str:
    """The provider one model id belongs to, by its shape (see provider_of)."""
    if BEDROCK_MODEL.search(model):
        return "bedrock"
    if VERTEX_MODEL.fullmatch(model):
        return "vertex"
    if ANTHROPIC_MODEL.fullmatch(model):
        return "anthropic"
    return "unknown"


def transcripts_folder() -> Path:
    """The folder transcripts are saved in: VIDHI_TRANSCRIPTS_DIR if set, else DEFAULT_FOLDER."""
    chosen = os.environ.get(FOLDER_VARIABLE)
    return Path(chosen) if chosen else DEFAULT_FOLDER


def save_transcript(folder: Path, name: str, text: str, *, known: tuple[str, ...] = ()) -> str:
    """Save a run's transcript with secrets masked, and return the run record's pointer to it.

    The pointer is "local:<name>", the file's name inside folder, or MISSING when the file could
    not be written. A failed save must not lose the run record (spec 002 AC44), so the error is
    reported on stderr instead of raised.

    How:
    1. refuse a name that is not a plain file name ("a/b", "..", ""), so a file can never land
       outside folder;
    2. mask the whole text (secret-looking values, plus the run's own tokens by value);
    3. create the folder, if new, readable only by its owner (0700) and the file likewise
       (0600), because a transcript holds everything the run saw; on Windows these modes are
       mostly ignored and the user profile's own permissions apply;
    4. write the file as UTF-8. Any error from the file system means MISSING.
    """
    if not name or name in (".", "..") or Path(name).name != name or "\\" in name or "\0" in name:
        print(f"Refused transcript name {name!r}: not a plain file name.", file=sys.stderr)
        return MISSING
    masked = mask(text, known=known)
    try:
        # A new folder is made 0700; a folder the person already chose keeps its own mode.
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        # os.open sets the mode as the file is created, so it is never readable by others.
        handle = os.open(folder / name, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            file.write(masked)
    except OSError as error:
        print(f"Could not save the transcript in {folder}: {error}", file=sys.stderr)
        return MISSING
    return f"local:{name}"
