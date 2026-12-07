"""Keeping each team run's transcript, and naming the provider it ran on (spec 002 AC43, AC44).

Why: evals and model comparisons need the whole run, not only its result, and a run record must
say which provider and models produced it. The transcript stays on the machine that ran the step
and is never posted on GitHub, because a PR comment is readable by everyone with access to the
PR and keeps its edit history.
"""

import os
import sys
from collections.abc import Mapping
from pathlib import Path

from vidhi.secretscan import mask

# Where transcripts go when the person has not chosen a folder: under their home folder, outside
# every repository, so a transcript is never committed by accident.
DEFAULT_FOLDER = Path.home() / ".vidhi" / "transcripts"
FOLDER_VARIABLE = "VIDHI_TRANSCRIPTS_DIR"
# The variables Claude Code reads to choose a cloud provider instead of Anthropic's own API, in
# the order Claude Code is assumed to check them (source: code.claude.com/docs/en/amazon-bedrock
# and google-vertex-ai). Only the selection is named here; credentials are another matter.
PROVIDER_VARIABLES = (("CLAUDE_CODE_USE_BEDROCK", "bedrock"), ("CLAUDE_CODE_USE_VERTEX", "vertex"))
# What the run record says when no transcript could be written.
MISSING = "missing"


def provider_of(env: Mapping[str, str]) -> str:
    """The provider a Claude Code run with this environment uses: bedrock, vertex or anthropic.

    Why from the run's own environment: the record must name the provider the run really used,
    and a variable set only in the person's shell does not reach the run unless it is passed on.
    How: the first selection variable set to a value other than "", "0" or "false" wins.
    """
    for variable, name in PROVIDER_VARIABLES:
        if env.get(variable, "").strip().lower() not in ("", "0", "false"):
            return name
    return "anthropic"


def transcripts_folder() -> Path:
    """The folder transcripts are saved in: VIDHI_TRANSCRIPTS_DIR if set, else DEFAULT_FOLDER."""
    chosen = os.environ.get(FOLDER_VARIABLE)
    return Path(chosen) if chosen else DEFAULT_FOLDER


def save_transcript(folder: Path, name: str, text: str, *, known: tuple[str, ...] = ()) -> str:
    """Save a run's transcript with secrets masked, and return the run record's pointer to it.

    The pointer is "local:<name>", the file's name inside folder, or MISSING when the file could
    not be written. A failed save must not lose the run record (spec 002 AC44), so the error is
    reported on stderr instead of raised.

    How: mask the whole text (secret-looking values, plus the run's own tokens by value), create
    the folder if needed, and write the file as UTF-8. Any error from the file system means
    MISSING.
    """
    masked = mask(text, known=known)
    try:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(masked, encoding="utf-8")
    except OSError as error:
        print(f"Could not save the transcript in {folder}: {error}", file=sys.stderr)
        return MISSING
    return f"local:{name}"
