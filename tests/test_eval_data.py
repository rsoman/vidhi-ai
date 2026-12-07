"""Edge cases from the independent review of the eval data change (spec 002 AC43, AC44)."""

import os
import stat
import sys
from pathlib import Path

import pytest

from vidhi.transcript import provider_of, save_transcript


@pytest.mark.AC43
@pytest.mark.parametrize(
    ("models", "provider"),
    [
        (("claude-sonnet-x",), "anthropic"),
        (("us.anthropic.claude-sonnet-x-v1:0",), "bedrock"),
        (("arn:aws:bedrock:us-east-1:1:inference-profile/x",), "bedrock"),
        (("claude-sonnet-x@20260101",), "vertex"),
        (("my-gateway-model",), "unknown"),
        ((), "unknown"),
        (("claude-sonnet-x", "us.anthropic.claude-haiku-x-v1:0"), "unknown"),
    ],
)
def test_the_provider_comes_from_the_model_ids_the_run_used(
    models: tuple[str, ...], provider: str
) -> None:
    assert provider_of(models) == provider


@pytest.mark.AC44
def test_the_runs_own_tokens_are_masked_by_value(tmp_path: Path) -> None:
    secret = "plain-looking-value-" + "1234567890"
    pointer = save_transcript(tmp_path, "t.jsonl", f'{{"text": "{secret}"}}\n', known=(secret,))
    text = (tmp_path / pointer.removeprefix("local:")).read_text(encoding="utf-8")
    assert secret not in text


@pytest.mark.AC44
@pytest.mark.skipif(sys.platform == "win32", reason="POSIX file modes")
def test_a_transcript_is_readable_only_by_its_owner(tmp_path: Path) -> None:
    folder = tmp_path / "transcripts"
    save_transcript(folder, "t.jsonl", "{}\n")
    assert stat.S_IMODE(os.stat(folder).st_mode) == 0o700
    assert stat.S_IMODE(os.stat(folder / "t.jsonl").st_mode) == 0o600


@pytest.mark.AC44
@pytest.mark.parametrize("name", ["../escape.jsonl", "a/b.jsonl"])
def test_a_transcript_name_cannot_leave_its_folder(tmp_path: Path, name: str) -> None:
    assert save_transcript(tmp_path / "t", name, "{}\n") == "missing"
    assert not (tmp_path / "escape.jsonl").exists()
